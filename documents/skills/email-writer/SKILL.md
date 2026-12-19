---
name: email-writer
description: "Drafts and improves work emails in the user's language - purpose in the first line, the action and deadline for the reader, structure and length by type (request, reply, follow-up, status update, escalation, decline, introduction, meeting request and recap), tone set by the relationship, and a pre-send check. Use when the user asks to write, reply to, shorten, translate or improve an email or a similar work message. Drafts only; the user sends. Not for meeting minutes (meeting-notes), RFIs (rfi-writer), document transmittals (transmittal) or long documents translated with a glossary (translation-glossary)."
license: MIT
---

# Email writer

Write drafts only. Never send, schedule or forward on the user's behalf unless they ask
for it explicitly in the chat. Ask before you add any recipient they did not name.

## Before drafting

Use what the user gave you. Ask only for what is missing:

* the recipient and your relationship (client, manager, colleague, supplier, stranger);
* the one outcome you want from this email;
* the deadline, plus any facts or attachments to mention;
* the language and how formal it should be.

Never invent facts, figures, dates or commitments. Leave `[TBC: ...]` in the draft and
list the items under it.

## Structure

1. **Subject:** specific and searchable. Put the action and deadline in it when there
   is one ("Approval needed: Q1 budget by Fri 20 Dec").
2. **First line:** the purpose or the request. No warm-up paragraph. The first two lines
   show in the inbox preview, so they must carry the ask.
3. **Body:** only the context the reader needs to act. Use bullets for several items and
   numbered points for questions you want answered.
4. **Ask:** who does what, and by when.
5. **Close:** one line, then the signature.

Keep it under about 150 words. If it needs more, attach a document and summarise it.

## By type

| Type | Must contain |
|---|---|
| Request | What, why (one line), deadline, how to reply |
| Reply | The answer first, then the reasons. Quote only the part you answer |
| Follow-up | Reference to the earlier email (date or subject), what is still open, a new deadline. Neutral tone, no blame |
| Status update | Status in one line (on track / at risk / late), progress, issues, decisions needed |
| Escalation | Facts, impact, what has been tried, the decision or help needed, the deadline. No emotion |
| Decline | Thanks, a clear no, a short reason, an alternative if there is one |
| Meeting request | Purpose, the proposed times with time zone, duration, attendees, agenda. Across time zones, send a calendar invite as well |
| Meeting recap | Short cover email only; the minutes themselves: see `meeting-notes` |

## Tone

* Write in the language the user asks for, or the language of the email you answer, with
  the forms of address customary for it (titles, honorifics, formal "you"). Mirror the
  recipient's formality; be more formal with a new client or someone senior.
* Direct, plain verbs ("please confirm"), no emoji or all-caps; state the deadline
  instead of "urgent".

## An email is a record

* Do not promise scope, price or dates the user has not confirmed: the email may be
  read later as a commitment.
* If a contract requires formal notice (claims, delays, termination), check its notice
  clause: method, address, deadline. An ordinary email may not count as notice; tell the
  user.
* Large files: share a link instead of attaching. Many mail systems reject messages
  above a few tens of MB.

## Pre-send check

* [ ] Recipients, cc and bcc are right, and replies to many go to the right person
* [ ] Every attachment mentioned is attached
* [ ] Names, dates, numbers and amounts are correct
* [ ] The subject matches the body, and the ask and deadline are explicit
* [ ] There is no confidential content meant for other people (check forwarded threads)

## Pitfalls

* Relative dates ("tomorrow", "next Friday") go wrong when the email is read later or in
  another time zone; write the date with the weekday, and the time zone for meetings.
* Several unrelated asks in one email: usually only the first gets answered. Number them
  or send separate emails.
* Mentioning an attachment you cannot attach: list the files for the user to add.
* Replying to a long thread: earlier messages may hold content not meant for the new
  recipients; trim the quoted thread.

## Hand over

Give the subject line, then the body ready to paste, then a short list of the
assumptions and `[TBC]` items for the user to fill.

## Limits

* The skill cannot check recipient addresses, distribution lists or attachments, and
  does not send (by design).
* Politeness conventions in another language: for an important email, have a native
  speaker read the draft.
