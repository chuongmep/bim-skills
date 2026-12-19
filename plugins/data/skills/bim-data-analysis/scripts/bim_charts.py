# /// script
# requires-python = ">=3.10"
# dependencies = ["polars>=1.0", "pandas>=2.0", "pyarrow>=14", "matplotlib>=3.8", "seaborn>=0.13"]
# ///
"""Chart BIM data exported by sqlite-bim: element counts, property completeness, model diff.

Input is the SQLite file written by ``ifc_to_sqlite.py`` or the folder it wrote with
``--csv``. The data behind the chart is printed to stdout (table, CSV or JSON), so the
numbers can be checked; the chart is written only when ``--out`` is given (.png, .svg, .pdf).

Examples::

    uv run scripts/bim_charts.py project.sqlite counts --by storey --out counts.png
    uv run scripts/bim_charts.py project.sqlite completeness --pset Pset_WallCommon --out fill.png
    uv run scripts/bim_charts.py v1.sqlite diff --against v2.sqlite --format csv

``counts`` and ``completeness`` leave out spatial elements (site, building, storey, space)
and non-physical feature elements (openings, projections, virtual elements;
``--all-classes`` keeps them). Elements without a storey are shown as "(no storey)". With
several models in the input, storeys are keyed "model: storey", because "Level 1" of the
architectural and the structural model are different storeys; storeys are ordered by
elevation and drawn as stacked bars.

Limits: the charts show what the exporter wrote (missing Psets look like empty data),
``diff`` matches GlobalIds only (no property changes: use model-diff), and counts are model
based, not a bill of quantities.

``completeness`` warns on stderr when a named property or class occurs nowhere in the input
(a typo looks like 0 %), and when ``--class`` names a class that needs ``--all-classes``.

Exit codes: 0 chart or table written, 2 bad input or nothing matched the filters.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sqlite3
import sys
from pathlib import Path

import polars as pl

TABLES = ("models", "elements", "properties")
CHART_SUFFIXES = {".png", ".svg", ".pdf"}
SPATIAL_CLASSES = {
    "IfcProject",
    "IfcSite",
    "IfcBuilding",
    "IfcBuildingStorey",
    "IfcSpace",
    "IfcSpatialZone",
    "IfcExternalSpatialElement",
    "IfcFacility",
    "IfcFacilityPart",
    "IfcBridge",
    "IfcBridgePart",
    "IfcRoad",
    "IfcRoadPart",
    "IfcRailway",
    "IfcRailwayPart",
    "IfcMarineFacility",
    "IfcMarinePart",
    "IfcFacilityPartCommon",
}
NON_PHYSICAL_CLASSES = {
    "IfcFeatureElement",
    "IfcFeatureElementAddition",
    "IfcFeatureElementSubtraction",
    "IfcOpeningElement",
    "IfcOpeningStandardCase",
    "IfcProjectionElement",
    "IfcSurfaceFeature",
    "IfcVoidingFeature",
    "IfcVirtualElement",
    "IfcEdgeFeature",
    "IfcChamferEdgeFeature",
    "IfcRoundedEdgeFeature",
    "IfcEarthworksCut",
}
NO_STOREY = "(no storey)"
DIFF_COLOURS = {"removed": "#d55e00", "added": "#0072b2", "kept": "#bbbbbb"}  # colour-blind safe


class InputError(Exception):
    """Bad input: reported on stderr with exit code 2."""


def load(path: Path) -> dict[str, pl.DataFrame]:
    """Read the models, elements and properties tables as all-text frames."""
    frames: dict[str, pl.DataFrame] = {}
    if path.is_dir():
        for table in TABLES:
            csv_path = path / f"{table}.csv"
            if not csv_path.is_file():
                raise InputError(f"{csv_path} not found (expected the --csv output of ifc_to_sqlite.py)")
            frames[table] = pl.read_csv(csv_path, infer_schema=False)
        return frames
    if not path.is_file():
        raise InputError(f"{path} not found")
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            for table in TABLES:
                cur = con.execute(f"SELECT * FROM {table}")
                columns = [c[0] for c in cur.description]
                rows = cur.fetchall()
                frames[table] = pl.DataFrame(
                    [[None if v is None else str(v) for v in row] for row in rows],
                    schema={c: pl.String for c in columns},
                    orient="row",
                )
        finally:
            con.close()
    except sqlite3.DatabaseError as exc:
        raise InputError(f"cannot read {path}: {exc} (expected the output of ifc_to_sqlite.py)") from exc
    return frames


def filter_models(frames: dict[str, pl.DataFrame], models: list[str] | None) -> dict[str, pl.DataFrame]:
    if not models:
        return frames
    known = set(frames["models"]["model"].to_list())
    missing = [m for m in models if m not in known]
    if missing:
        raise InputError(f"unknown model(s) {missing}; available: {sorted(known)}")
    return {name: df.filter(pl.col("model").is_in(models)) for name, df in frames.items()}


def counts(frames: dict[str, pl.DataFrame], by: str | None, all_classes: bool = False) -> pl.DataFrame:
    elements = frames["elements"]
    if not all_classes:
        excluded = SPATIAL_CLASSES | NON_PHYSICAL_CLASSES
        elements = elements.filter(~pl.col("ifc_class").is_in(sorted(excluded)))
    several = elements["model"].n_unique() > 1
    if by == "storey":
        label = pl.col("storey").fill_null(NO_STOREY)
        if several:  # "Level 1" of two models are two storeys
            label = pl.concat_str(pl.col("model"), pl.lit(": "), label)
        elements = elements.with_columns(
            label.alias("storey"),
            pl.col("storey_elevation").cast(pl.Float64, strict=False).alias("_elevation"),
        )
    keys = ["ifc_class"] + ([by] if by else [])
    data = (
        elements.with_columns(pl.col(keys).fill_null("(none)")).group_by(keys).agg(pl.len().alias("elements"))
    )
    if by == "storey":
        order = (
            elements.group_by("storey")
            .agg(pl.col("_elevation").min().alias("elevation_m"))
            .with_columns(pl.col("elevation_m").fill_null(float("inf")))
        )
        return (
            data.join(order, on="storey")
            .sort(["ifc_class", "elevation_m", "storey"])
            .with_columns(
                pl.when(pl.col("elevation_m").is_infinite())
                .then(None)
                .otherwise(pl.col("elevation_m"))
                .alias("elevation_m")
            )
        )
    return data.sort(["elements", *keys], descending=[True, *([False] * len(keys))])


def warn_unknown(
    frames: dict[str, pl.DataFrame],
    properties: list[str] | None,
    classes: list[str] | None,
    all_classes: bool,
) -> None:
    """Name filters that can only give 0 % or drop out: typos, and classes left out by default."""
    props = frames["properties"].select(pl.concat_str("pset", pl.lit("."), "name").unique()).to_series()
    present = {
        "property": (properties or [], props.drop_nulls().to_list()),
        "class": (classes or [], frames["elements"]["ifc_class"].drop_nulls().unique().to_list()),
    }
    for label, (wanted, known) in present.items():
        for name in wanted:
            if name in known:
                if label == "class" and not all_classes and name in SPATIAL_CLASSES | NON_PHYSICAL_CLASSES:
                    print(f"warning: {name} is left out by default; add --all-classes", file=sys.stderr)
                continue
            close = difflib.get_close_matches(name, known, n=1, cutoff=0.8)
            hint = f"; did you mean {close[0]}?" if close else ""
            print(f"warning: {label} {name} is on no element in the input{hint}", file=sys.stderr)


def completeness(
    frames: dict[str, pl.DataFrame],
    properties: list[str] | None,
    pset: str | None,
    classes: list[str] | None,
    top: int,
    all_classes: bool = False,
) -> pl.DataFrame:
    """Share of elements per class with a non-empty value, for each chosen property."""
    elements = frames["elements"].select("model", "guid", "ifc_class")
    if not all_classes:
        excluded = SPATIAL_CLASSES | NON_PHYSICAL_CLASSES
        elements = elements.filter(~pl.col("ifc_class").is_in(sorted(excluded)))
    if classes:
        elements = elements.filter(pl.col("ifc_class").is_in(classes))
    filled = (
        frames["properties"]
        .filter(pl.col("value").is_not_null() & (pl.col("value").str.strip_chars() != ""))
        .with_columns(pl.concat_str("pset", pl.lit("."), "name").alias("property"))
    )
    if pset:
        filled = filled.filter(pl.col("pset") == pset)
    if properties:
        chosen = properties
    else:
        chosen = (
            filled.group_by("property")
            .agg(pl.len().alias("n"))
            .sort(["n", "property"], descending=[True, False])
            .head(top)["property"]
            .to_list()
        )
    if not chosen:
        return pl.DataFrame(
            schema={
                "ifc_class": pl.String,
                "property": pl.String,
                "elements": pl.UInt32,
                "filled": pl.UInt32,
                "pct": pl.Float64,
            }
        )
    per_class = elements.group_by("ifc_class").agg(pl.len().alias("elements"))
    hits = (
        filled.filter(pl.col("property").is_in(chosen))
        .select("model", "guid", "property")
        .unique()
        .join(elements, on=["model", "guid"])
        .group_by("ifc_class", "property")
        .agg(pl.len().alias("filled"))
    )
    grid = (
        per_class.join(pl.DataFrame({"property": chosen}), how="cross")
        .join(hits, on=["ifc_class", "property"], how="left")
        .with_columns(pl.col("filled").fill_null(0).cast(pl.UInt32))
        .with_columns((100.0 * pl.col("filled") / pl.col("elements")).round(1).alias("pct"))
    )
    if not classes:  # drop classes that carry none of the chosen properties
        used = grid.group_by("ifc_class").agg(pl.col("filled").sum().alias("any")).filter(pl.col("any") > 0)
        grid = grid.join(used.select("ifc_class"), on="ifc_class")
    if not properties:
        # Picked automatically: a property no element of a class carries is most likely not
        # meant for that class (Pset_WallCommon on a column), so leave the cell empty, not 0 %.
        grid = grid.with_columns(
            pl.when(pl.col("filled") > 0).then(pl.col("pct")).otherwise(None).alias("pct")
        )
    return grid.select("ifc_class", "property", "elements", "filled", "pct").sort("ifc_class", "property")


def diff(base: dict[str, pl.DataFrame], other: dict[str, pl.DataFrame]) -> pl.DataFrame:
    """Elements added, removed and kept per IFC class, matched by GlobalId.

    "kept" only means the GlobalId exists in both; attribute changes need model-diff.
    """
    a = base["elements"].select("guid", "ifc_class").unique("guid")
    b = other["elements"].select("guid", "ifc_class").unique("guid")
    removed = a.join(b, on="guid", how="anti").with_columns(pl.lit("removed").alias("change"))
    added = b.join(a, on="guid", how="anti").with_columns(pl.lit("added").alias("change"))
    kept = b.join(a.select("guid"), on="guid", how="semi").with_columns(pl.lit("kept").alias("change"))
    return (
        pl.concat([removed, added, kept])
        .group_by("ifc_class", "change")
        .agg(pl.len().alias("elements"))
        .sort("ifc_class", "change")
    )


def source_note(*frame_sets: dict[str, pl.DataFrame]) -> str:
    files: list[str] = []
    dates: list[str] = []
    for frames in frame_sets:
        files += [f for f in frames["models"]["file"].to_list() if f]
        if "exported_at" in frames["models"].columns:
            dates += [d for d in frames["models"]["exported_at"].to_list() if d]
    note = "Source: " + ", ".join(files)
    if dates:
        note += f" | data extracted {max(dates)[:10]}"
    return note


def plot(kind: str, data: pl.DataFrame, out: Path, title: str, note: str, by: str | None) -> None:
    import matplotlib

    matplotlib.use("Agg")  # no display needed
    import matplotlib.pyplot as plt
    import seaborn as sns
    from matplotlib.ticker import MaxNLocator

    sns.set_theme(style="whitegrid", context="notebook")
    frame = data.to_pandas()  # seaborn 0.13 does not accept Polars frames
    if kind == "completeness":
        table = frame.pivot(index="ifc_class", columns="property", values="pct")
        fig, ax = plt.subplots(figsize=(max(6, 0.9 * table.shape[1] + 3), max(3, 0.45 * table.shape[0] + 2)))
        ax.grid(False)
        sns.heatmap(
            table,
            annot=True,
            fmt=".0f",
            vmin=0,
            vmax=100,
            cmap="viridis",
            cbar_kws={"label": "elements with a value (%)"},
            linewidths=0.5,
            ax=ax,
        )
        ax.set_xlabel("property (pset.name)")
        ax.set_ylabel("IFC class")
        plt.setp(ax.get_xticklabels(), rotation=40, ha="right")
    elif kind == "counts" and by:
        # stacked bars, segments in storey elevation order (or model order)
        order = (
            list(dict.fromkeys(frame.sort_values("elevation_m", na_position="last")[by]))
            if by == "storey"
            else sorted(frame[by].unique())
        )
        table = frame.pivot_table(
            index="ifc_class", columns=by, values="elements", aggfunc="sum", fill_value=0
        )
        table = table[order]
        table = table.loc[table.sum(axis=1).sort_values().index]
        fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * len(table) + 1.5)))
        colours = sns.color_palette("viridis", n_colors=len(order))
        table.plot.barh(stacked=True, ax=ax, color=colours, width=0.75)
        ax.legend(title=by, bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel("elements (count)")
        ax.set_ylabel("IFC class")
    else:
        hue = by if kind == "counts" else "change"
        n_rows = frame["ifc_class"].nunique()
        fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * n_rows + 1.5)))
        style = {}
        if kind == "diff":  # fixed colours so "removed" looks the same in every report
            style = {
                "hue_order": [c for c in DIFF_COLOURS if c in set(frame["change"])],
                "palette": DIFF_COLOURS,
            }
        sns.barplot(data=frame, x="elements", y="ifc_class", hue=hue, orient="h", ax=ax, **style)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel("elements (count)")
        ax.set_ylabel("IFC class")
    fig.suptitle(title, y=1.02)
    ax.set_title(note, fontsize=8, color="0.35")  # source files and export date under the title
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)


def emit(data: pl.DataFrame, fmt: str) -> None:
    if fmt == "csv":
        sys.stdout.write(data.write_csv())
    elif fmt == "json":
        print(json.dumps(data.to_dicts(), indent=2))
    else:
        with pl.Config(
            tbl_rows=-1,
            tbl_cols=-1,
            tbl_hide_dataframe_shape=True,
            tbl_hide_column_data_types=True,
            fmt_str_lengths=80,
            tbl_formatting="ASCII_FULL_CONDENSED",  # box-drawing characters break cp1252 consoles
        ):
            print(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Example: bim_charts.py project.sqlite counts --by storey --out counts.png. "
        "Exit codes: 0 done, 2 bad input or no data.",
    )
    parser.add_argument("input", type=Path, help="SQLite file or CSV folder from ifc_to_sqlite.py")
    parser.add_argument("chart", choices=["counts", "completeness", "diff"])
    parser.add_argument("--out", type=Path, help="chart file to write (.png, .svg or .pdf)")
    parser.add_argument(
        "--format",
        choices=["table", "csv", "json"],
        default="table",
        help="how to print the data behind the chart",
    )
    parser.add_argument("--model", action="append", help="only this model (file stem); repeatable")
    parser.add_argument("--by", choices=["storey", "model"], help="counts: split bars by storey or model")
    parser.add_argument(
        "--all-classes",
        action="store_true",
        help="counts/completeness: keep spatial and other non-physical elements "
        "(site, storey, space, openings)",
    )
    parser.add_argument("--pset", help="completeness: only properties of this property set")
    parser.add_argument(
        "--property",
        action="append",
        dest="properties",
        metavar="PSET.NAME",
        help="completeness: property to check, e.g. Pset_WallCommon.FireRating; repeatable",
    )
    parser.add_argument(
        "--class",
        action="append",
        dest="classes",
        metavar="IFCCLASS",
        help="completeness: only this IFC class; repeatable",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=12,
        help="completeness: how many of the most used properties to show (default 12)",
    )
    parser.add_argument("--against", type=Path, help="diff: the newer SQLite file or CSV folder")
    parser.add_argument("--title", help="chart title")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.out and args.out.suffix.lower() not in CHART_SUFFIXES:
        print(f"error: --out must end in one of {sorted(CHART_SUFFIXES)}", file=sys.stderr)
        return 2
    if args.chart == "diff" and not args.against:
        print("error: diff needs --against NEWER", file=sys.stderr)
        return 2
    try:
        frames = filter_models(load(args.input), args.model)
        if args.chart == "counts":
            data = counts(frames, args.by, args.all_classes)
            title = args.title or "Elements per IFC class" + (f" and {args.by}" if args.by else "")
            note = source_note(frames)
        elif args.chart == "completeness":
            warn_unknown(frames, args.properties, args.classes, args.all_classes)
            data = completeness(frames, args.properties, args.pset, args.classes, args.top, args.all_classes)
            title = args.title or "Property completeness by IFC class"
            note = source_note(frames)
        else:
            other = filter_models(load(args.against), args.model)
            data = diff(frames, other)
            title = args.title or f"Change by IFC class: {args.input.stem} to {args.against.stem}"
            note = source_note(frames, other)
            if data.filter(pl.col("change") == "kept").height == 0:
                print(
                    "warning: no GlobalId is shared between the two inputs; the exporter may "
                    "regenerate GUIDs, so 'added' and 'removed' are not reliable",
                    file=sys.stderr,
                )
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if data.height == 0:
        print("error: no data matched the filters", file=sys.stderr)
        return 2

    if args.out:  # chart first: a console error while printing must not lose the file
        plot(args.chart, data, args.out, title, note, args.by)
        print(f"wrote {args.out}", file=sys.stderr)
    emit(data, args.format)
    return 0


if __name__ == "__main__":
    sys.exit(main())
