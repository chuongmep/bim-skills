# Dynamo resources

Curated from [Awesome-Dynamo](https://github.com/chuongmep/Awesome-Dynamo)
([book](https://chuongmep.github.io/Awesome-Dynamo/intro.html)), which has more links per
topic. Check that a package or sample targets your Dynamo version and Python engine
(CPython3) before using it.

## Official

| Resource | Use |
|---|---|
| [Dynamo BIM](https://dynamobim.org/) | Home, downloads, blog |
| [Release notes](https://github.com/DynamoDS/Dynamo/wiki/Release-Notes) | What changed per version |
| [Dynamo Builds](https://dynamobuilds.com/) | Daily and release builds (Sandbox) |
| [Dynamo Primer](https://primer2.dynamobim.org/) | Official guide, from nodes to custom packages |
| [Dynamo Dictionary](https://dictionary.dynamobim.com) | What each built-in node does |
| [Developer docs](https://developer.dynamobim.org/) | Zero-Touch, NodeModel, extensions, packages |
| [Keyboard shortcuts](https://github.com/DynamoDS/Dynamo/wiki/Dynamo-Keyboard-Shortcuts) | Editor shortcuts |
| [Dynamo forum](https://forum.dynamobim.com/) | Questions and answers |

## Python nodes

| Resource | Use |
|---|---|
| [Dynamo Python Primer](https://dynamopythonprimer.gitbook.io/dynamo-python-primer/) | Python in Dynamo, Revit API from Python |
| [Python templates (Primer)](https://primer.dynamobim.org/10_Custom-Nodes/10-6_Python-Templates.html) | Set a default Python node template |
| [Access to Python 3 modules](https://github.com/DynamoDS/Dynamo/wiki/Access-to-Python-3-modules-(Workaround)) | Add pip packages to CPython3 |
| [Customizing the Python 3 installation](https://github.com/DynamoDS/Dynamo/wiki/Customizing-Dynamo%27s-Python-3-installation) | Point Dynamo at another Python |
| [Dynamo-Python (giobel)](https://giobel.github.io/Dynamo-Python/) | Revit API snippets |
| [Dynamo-Python-Samples (Cyril Poupin)](https://github.com/Cyril-Pop/Dynamo-Python-Samples) | Samples, many CPython3 |
| [dynamoPython (Amoursol)](https://github.com/Amoursol/dynamoPython) | Teaching examples |

## Zero-Touch nodes (C#)

A Zero-Touch library is a plain .NET class library: public static methods and constructors
become nodes, with no Dynamo UI code. Use NodeModel (explicit nodes) only for custom UI.

Guides, in reading order:

| Resource | Use |
|---|---|
| [Developer Primer: getting started](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/1-getting-started) | Official start: project setup, references, first node |
| [Developer Primer: Zero-Touch case study (grid node)](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/2-zero-touch-case-study-grid-node) | A full worked node |
| [Developer Primer: going further with Zero-Touch](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/4-going-further-with-zero-touch) | Multiple outputs, attributes, disposal, naming |
| [Developer Primer: Python in Zero-Touch nodes](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/3-executing-python-scripts-in-zero-touch-nodes-c) | Run Python from a C# node |
| [Developer Primer: developing for Dynamo for Revit](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/11-developing-for-dynamo-for-revit) | Revit elements, wrappers, transactions in C# |
| [Developer Primer: build a package from Visual Studio](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/1-build-a-package-from-visual-studio), [publish a package](https://primer2.dynamobim.org/1_developer_primer_intro/3_developing_for_dynamo/4_publish_a_package) | Package layout (`pkg.json`, `bin/`) and publishing |
| [Zero-Touch Plugin Development (wiki)](https://github.com/DynamoDS/Dynamo/wiki/Zero-Touch-Plugin-Development) | Reference: attributes (`MultiReturn`, `IsVisibleInDynamoLibrary`, `DefaultArgument`), migration notes |
| [Add icons for a Zero-Touch assembly (wiki)](https://github.com/DynamoDS/Dynamo/wiki/Add-Icons-for-a-Zero-Touch-Assembly) | Node icons via a resources assembly |
| [London Hackathon 2019: Zero-Touch](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/03-ZeroTouch/00-Introduction.html) | Workshop: [setup](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/03-ZeroTouch/01-Setup.html), [type mapping](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/03-ZeroTouch/02-ZeroTouchMapping.html), [Dynamo nodes](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/03-ZeroTouch/03-DynamoNodeDevelopment.html), [Revit nodes](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/03-ZeroTouch/04-RevitNodeDevelopment.html); later chapters cover [explicit nodes](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/04-ExplicitNodes/00-Introduction.html) and [extensions](https://alvpickmans.github.io/DynamoDevelopment-London-Hackathon-2019/05-Extension/00-Introduction.html) (Dynamo 2.0 era) |

Repositories:

| Repository | Use |
|---|---|
| [DynamoDS/DynamoSamples](https://github.com/DynamoDS/DynamoSamples) | Official, maintained samples: Zero-Touch, NodeModel, view extensions |
| [DynamoDS/ZeroTouchEssentials](https://github.com/DynamoDS/ZeroTouchEssentials) | Small Zero-Touch examples (defaults, multiple returns, documentation); archived 2018, concepts still apply |
| [DynamoDS/Dynamo](https://github.com/DynamoDS/Dynamo) | Core source; [wiki](https://github.com/DynamoDS/Dynamo/wiki) has dev notes |
| [DynamoDS/DynamoRevit](https://github.com/DynamoDS/DynamoRevit) | Revit node library source: how built-in Revit nodes wrap elements |
| [DynamoDS/DynamoPrimerNew](https://github.com/DynamoDS/DynamoPrimerNew) | Source of Primer 2, including the developer primer |
| [alvpickmans/DynamoDevelopment-London-Hackathon-2019](https://github.com/alvpickmans/DynamoDevelopment-London-Hackathon-2019) | Hackathon workshop source |
| [alvpickmans/Dynamo-Dev-Starter-Kit](https://github.com/alvpickmans/Dynamo-Dev-Starter-Kit) | Visual Studio templates for Zero-Touch and explicit nodes |
| [DynamoDS/DynamoText](https://github.com/DynamoDS/DynamoText), [DynamoDS/DynamoPack](https://github.com/DynamoDS/DynamoPack) | Small real Zero-Touch libraries to read |
| [DynamoDS/RevitTestFramework](https://github.com/DynamoDS/RevitTestFramework) | Run tests inside Revit |

Reference the `DynamoVisualProgramming.*` NuGet packages (for example
[ZeroTouchLibrary](https://www.nuget.org/packages/DynamoVisualProgramming.ZeroTouchLibrary))
matching the target Dynamo version, with copy-local off.

## DesignScript (Code Blocks)

* [Dynamo language guide v1 (PDF)](https://dynamobim.org/wp-content/uploads/forum-assets/colin-mccroneautodesk-com/07/10/Dynamo_language_guide_version_1.pdf):
  DesignScript syntax, replication guides, imperative blocks.
* [DesignScript language guide (PDF)](https://dynamobim.org/wp-content/links/DesignScriptGuide.pdf).

## Packages

Find and install from the [Package Manager](https://dynamopackages.com/); pin versions (see
Packages in the skill). Widely used, open source:

| Package | Focus |
|---|---|
| [Clockwork](https://github.com/andydandy74/ClockworkForDynamo) | General Revit utilities |
| [archi-lab](https://github.com/ksobon/archilab) | Revit utilities |
| [Bumblebee](https://github.com/ksobon/Bumblebee) | Excel read and write |
| [Genius Loci](https://github.com/albandechasteigner/GeniusLociForDynamo) | Revit utilities |
| [Monocle](https://github.com/johnpierson/MonocleForDynamo), [Bang!](https://github.com/johnpierson/BangForDynamo) | Graph cleanup, view extensions |
| [Orchid](https://github.com/erfajo/OrchidForDynamo) | Revit documents, Excel, files |
| [OpenMEP](https://github.com/chuongmep/OpenMEP) | MEP |
| [DynaShape](https://github.com/LongNguyenP/DynaShape) | Constraint-based form finding |

## Running graphs outside Dynamo

Ribbon and launcher tools that run `.dyn` files for end users:
[Dyno](http://prorubim.com/en/tools/dyno/), [Nonica](https://nonica.io/),
[Orkestra](https://www.orkestra.online/). For a full button toolbar, see `pyrevit`.

## Learning

* Courses: [DiRoots Dynamo basic course](https://diroots.com/e-learning/dynamo-courses/dynamo-for-revit-basic-course/),
  [Learn Dynamo](https://learndynamo.com), [Dynamo Nodes](https://dynamonodes.com).
* Video: [DynamoBIM](https://www.youtube.com/channel/UCsTIj3LQmIeOaWl4SVCidZw/videos),
  [Dynamo Office Hours](https://www.youtube.com/playlist?list=PLdlF7MirPEC2yNFTGymESd3t7Xosfk9c2),
  [Aussie BIM Guru](https://www.youtube.com/channel/UCry22yTdpgEDdzIZig7NSMQ).
* Machine learning in Dynamo: [forum category](https://forum.dynamobim.com/t/about-the-machine-learning-category/56118),
  [Pandamo](https://github.com/SHKnudsen/Pandamo) (pandas), [DynamoOpenCV](https://github.com/Sancerio/DynamoOpenCV).
* Generative Design: [Generative Design primer](https://www.generativedesign.org/).
* Blogs: [The Building Coder](https://thebuildingcoder.typepad.com/) (Revit API).

## More open-source repositories

### Core

| Repository | Use |
|---|---|
| [DynamoDS/RefineryPrimer](https://github.com/DynamoDS/RefineryPrimer) | Official primer on generative design with Dynamo |
| [johnpierson/Relay](https://github.com/johnpierson/Relay) | Adds Dynamo graphs as Revit ribbon buttons; deployment pattern |

### Also useful

| Repository | Use |
|---|---|
| [andydandy74/Journalysis](https://github.com/andydandy74/Journalysis) | Dynamo package analysing Revit journals and worksharing logs |
| [DynamoDS/DynamoWorkshops](https://github.com/DynamoDS/DynamoWorkshops) | Official Dynamo workshop material and sample code |
| [Amoursol/dynamoDesignScript](https://github.com/Amoursol/dynamoDesignScript) | DesignScript workflow examples for Dynamo |
| [DynamoDS/Dynamo-Advance-Steel](https://github.com/DynamoDS/Dynamo-Advance-Steel) | Official Dynamo libraries for Advance Steel |
| [andydandy74/Monito](https://github.com/andydandy74/Monito) | Dynamo view extension; example for extension development |
| [DynamoDS/DynamoDictionary](https://github.com/DynamoDS/DynamoDictionary) | Official Dynamo node dictionary source |
| [DynamoDS/DSIronPython3](https://github.com/DynamoDS/DSIronPython3) | Official IronPython3 engine package/extension for Dynamo |
| [DynamoDS/ExportSampleImagesViewExtension](https://github.com/DynamoDS/ExportSampleImagesViewExtension) | Official Dynamo view extension sample |

## New projects (2026)

Created in 2026. Young projects: check recent activity, issues and license before
depending on one.

### Also useful

| Repository | Use | Created |
|---|---|---|
| [aussieBIMguru/Pickles](https://github.com/aussieBIMguru/Pickles) | C# zero-touch node package for Dynamo for Revit | 2026-06 |
