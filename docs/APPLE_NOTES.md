# Apple Notes Integration

Verified behavior on macOS 27 (Apple Notes, AppleScript `body` HTML import):

| HTML input | Notes result |
|---|---|
| `<table>` | **Real Notes table object** (styled cells, header bold) |
| `<ul>/<ol>` | Flattens to plain divs — bullets lost |
| `<h1>-<h6>` | Bold text; h1 renders largest |
| `<b>/<i>/<strong>/<em>` | Native bold/italic |
| `<pre>/<code>` | Monospaced block |
| `<a href>` | Clickable link |
| `<hr>` | Divider |
| Raw `<script>`/HTML in markdown | Escaped by renderer — inert text |

## Implementation

`NotesWriter.createNote(title:markdown:prompt:meta:)` renders the answer via
`MarkdownRenderer.renderNotesHTML` — a Notes-specific variant that emits
`<table>` for pipe tables and indented `•`/`1.` `<div>`s for lists (since
Notes flattens real lists). The `.md` source and `.html` preview keep semantic
HTML.

First save may trigger a macOS **Automation** permission prompt for Notes —
approve once. If denied, `.md`/`.html` outputs still save; the note error is
surfaced in the result, never silently swallowed.
