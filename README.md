<p align="center">
  <img src="assets/logo.svg" alt="Arena Desktop logo" width="96" />
</p>

<h1 align="center">Arena Desktop</h1>

<p align="center">
  <b>An unofficial desktop app for <a href="https://arena.ai">arena.ai</a> — chat, battles, a real Agent Mode,
  and models that can work on the files on your machine, all in one window.</b>
</p>

<div align="center">
  <a href="https://github.com/PlayzAe/arena.ai-desktop/stargazers"><img src="https://img.shields.io/github/stars/PlayzAe/arena.ai-desktop?style=flat-square&color=crimson" alt="GitHub stars" /></a>
  <a href="https://github.com/PlayzAe/arena.ai-desktop/releases/latest"><img src="https://img.shields.io/github/v/release/PlayzAe/arena.ai-desktop?style=flat-square" alt="Latest release" /></a>
  <img src="https://img.shields.io/badge/version-1.9.0-brightgreen?style=flat-square" alt="v1.9.0" />
  <img src="https://img.shields.io/badge/models-400%2B-10B981?style=flat-square" alt="400+ models" />
  <img src="https://img.shields.io/badge/Platform-Windows_(macOS%20%26%20Linux%20planned)-blue?style=flat-square" alt="Platform" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="MIT license" /></a>
</div>

<p align="center">
  <img src="docs/screenshots/v19-home.png" alt="Arena Desktop 1.9.0 home screen" width="900" />
</p>

> [!IMPORTANT]
> Arena Desktop is an **unofficial, community-built client**. It is not affiliated with or endorsed by Arena AI Inc.
> You sign in with your own arena.ai account and are responsible for following arena.ai's terms.
> The app never solves human checks for you — when arena.ai asks for one, you complete it yourself.

---

## Contents

- [Download](#download)
- [What's new in v1.9.0](#whats-new-in-v190)
- [Screenshots](#screenshots)
- [Earlier versions](#earlier-versions)
- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [Repository layout](#repository-layout)
- [Run from source](#run-from-source)
- [Tests](#tests)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Roadmap: macOS and Linux](#roadmap-macos-and-linux)
- [Translations](#translations)
- [Contributing](#contributing)

## What's new in v1.9.0

### New
- New look, new logo and app icon, and a light theme (Settings → Appearance: Dark, Light or Match Windows).
- Sidebar with chats grouped by day, instead of tabs along the top. Ctrl+B hides it.
- Settings and Connectors are full pages now, not popups.
- Connectors page: search, filters, real logos, and a clear split between Arena connectors and MCP servers.
- The header says whether your arena.ai account or your own API key is answering. They never mix.
- Your own keys now work in Text, Code and Web Search, and in more than one mode:
  - **Battle:** two of your models, names hidden until you vote.
  - **Side by Side:** two models you pick.
  - **Merge:** two models answer, then one combines them.
- Folder, permission mode and Workspace Sync sit in the message box, with tooltips.
- Answers type out smoothly. Appearance has switches for this, text size, reasoning and reduced motion.
- AI providers page: check which models your key can use.
- If npm on your PC is broken, the app says so and offers to repair Node.js.
- A Windows notification when a reply is fully finished while you're in another window. Quieter sounds, or none. (It now works without turning on the tray option.)

### Fixes
- Image generation: if arena.ai goes quiet, the app now reads the result from arena.ai's copy of the chat, shows the picture or arena.ai's own error, and never sends the request again by itself. Before, it could spend credits twice and show nothing.
- Generated images disappeared when you reopened a chat. They're saved with the chat now.
- Code mode said "Saved to your folder" after you had declined. "Send without saving files" now means that.
- The usage reset time says "tomorrow" when it is tomorrow.
- Approval requests no longer turn into "Declined by user" when you don't answer in time. The app waits for you.
- Bypass permissions now runs commands without asking, including chained ones. Commands that could wreck the computer are still blocked.
- A server error from your provider (500, 502, 503, 504) is retried twice. The error no longer shows raw HTML.
- Finish sounds played while a reply was still being written. Now it waits until everything is done.
- Usage showed the wrong number (4% used read as "96%"). It now matches, with the reset time.
- Hiding the sidebar broke the layout.
- The folder tree no longer shows a second time above the message box.
- A started chat keeps its folder.
- A React project's `index.html` no longer previews as a blank white box.
- Changing the model in a started chat keeps the chat.
- Updating keeps the old icon in Windows no more: setup refreshes it.

## Screenshots

Taken from the running 1.9.0 app. Click a section to open it, and click a picture to see it full size.

<details>
<summary><b>Chat and battles</b> (4 screenshots)</summary>
<br />

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-battle.png"><img src="docs/screenshots/v19-battle.png" alt="Battle: Two hidden models answer, then you vote." width="100%" /></a><br /><b>Battle</b><br /><sub>Two hidden models answer, then you vote.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-side-by-side.png"><img src="docs/screenshots/v19-side-by-side.png" alt="Side by Side: Two models you pick, same prompt." width="100%" /></a><br /><b>Side by Side</b><br /><sub>Two models you pick, same prompt.</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-agent.png"><img src="docs/screenshots/v19-agent.png" alt="Agent Mode: arena.ai's agent, in the app." width="100%" /></a><br /><b>Agent Mode</b><br /><sub>arena.ai's agent, in the app.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-chat-light.png"><img src="docs/screenshots/v19-chat-light.png" alt="Direct, light theme: One model, one conversation." width="100%" /></a><br /><b>Direct, light theme</b><br /><sub>One model, one conversation.</sub></td></tr>
</table>

</details>

<details>
<summary><b>Code, search and images</b> (4 screenshots)</summary>
<br />

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-code.png"><img src="docs/screenshots/v19-code.png" alt="Code: A built site with a live preview link." width="100%" /></a><br /><b>Code</b><br /><sub>A built site with a live preview link.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-search.png"><img src="docs/screenshots/v19-search.png" alt="Web Search: Answers from the web." width="100%" /></a><br /><b>Web Search</b><br /><sub>Answers from the web.</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-image.png"><img src="docs/screenshots/v19-image.png" alt="Image: Generated pictures stay in the chat." width="100%" /></a><br /><b>Image</b><br /><sub>Generated pictures stay in the chat.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-model-picker.png"><img src="docs/screenshots/v19-model-picker.png" alt="Model picker: Search, type tabs and model logos." width="100%" /></a><br /><b>Model picker</b><br /><sub>Search, type tabs and model logos.</sub></td></tr>
</table>

</details>

<details>
<summary><b>Working in your folder</b> (4 screenshots)</summary>
<br />

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-edits.png"><img src="docs/screenshots/v19-edits.png" alt="File edits: Each change shown as a diff, with undo." width="100%" /></a><br /><b>File edits</b><br /><sub>Each change shown as a diff, with undo.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-tools.png"><img src="docs/screenshots/v19-tools.png" alt="Commands: Command output right in the chat." width="100%" /></a><br /><b>Commands</b><br /><sub>Command output right in the chat.</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-workspace.png"><img src="docs/screenshots/v19-workspace.png" alt="Workspace panel: Your folder's files next to the chat." width="100%" /></a><br /><b>Workspace panel</b><br /><sub>Your folder's files next to the chat.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-permissions.png"><img src="docs/screenshots/v19-permissions.png" alt="Permission modes: Ask, Accept edits, Auto, Plan or Bypass." width="100%" /></a><br /><b>Permission modes</b><br /><sub>Ask, Accept edits, Auto, Plan or Bypass.</sub></td></tr>
</table>

</details>

<details>
<summary><b>Settings, connectors and more</b> (6 screenshots)</summary>
<br />

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-modes.png"><img src="docs/screenshots/v19-modes.png" alt="Modes: Battle, Agent, Side by Side, Direct." width="100%" /></a><br /><b>Modes</b><br /><sub>Battle, Agent, Side by Side, Direct.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-connectors.png"><img src="docs/screenshots/v19-connectors.png" alt="Connectors: Arena connectors and MCP servers." width="100%" /></a><br /><b>Connectors</b><br /><sub>Arena connectors and MCP servers.</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-settings.png"><img src="docs/screenshots/v19-settings.png" alt="Appearance: Dark, Light or Match Windows." width="100%" /></a><br /><b>Appearance</b><br /><sub>Dark, Light or Match Windows.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-notifications.png"><img src="docs/screenshots/v19-notifications.png" alt="Notifications: Sounds and the taskbar." width="100%" /></a><br /><b>Notifications</b><br /><sub>Sounds and the taskbar.</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/v19-providers.png"><img src="docs/screenshots/v19-providers.png" alt="AI providers: Use arena.ai or your own API key." width="100%" /></a><br /><b>AI providers</b><br /><sub>Use arena.ai or your own API key.</sub></td><td width="50%" valign="top"><a href="docs/screenshots/v19-home-light.png"><img src="docs/screenshots/v19-home-light.png" alt="Home, light theme: The start screen." width="100%" /></a><br /><b>Home, light theme</b><br /><sub>The start screen.</sub></td></tr>
</table>

</details>

<details>
<summary><b>Install and Windows notification</b> (2 screenshots)</summary>
<br />

<p align="center"><img src="docs/screenshots/v19-installer-ready.png" alt="Setup: the five install steps" width="300" /><br /><sub>One-click setup</sub></p>
<p align="center"><img src="docs/screenshots/v19-notification-toast.png" alt="Windows notification when a reply is finished" width="380" /><br /><sub>Windows tells you when a reply is finished</sub></p>

</details>

## Earlier versions

<details>
<summary>What was new in v1.8.0</summary>

### Connectors and MCP servers, rebuilt
- **Two tabs that never mix.** *Arena connectors* (Gmail, Drive, Supabase… run by arena.ai for the Arena Agent) and *MCP servers* (run by you, for the Local Agent and your own-key models). In own-key mode only MCP servers show.
- **110 MCP templates with logos**, searchable and filtered by category and by where they run. New: the hosted servers Claude lists as connectors (Slack, Notion, Linear, Asana, Atlassian, Canva, Figma, HubSpot, Stripe, PayPal, Square, Zapier, Shopify, Gmail, Google Calendar and Drive, Cloudflare, Vercel, Supabase and more), plus Tripo 3D, Higgsfield, 21st.dev Magic, Desktop Commander, Visual Studio Code, Browser MCP (Chrome and Brave), Android devices, OBS Studio, Minecraft, Telegram, YouTube transcripts, Firecrawl, n8n, Airtable, ElevenLabs, Docker and Kubernetes.
- **Guided setup.** Each template opens a three-step sheet: what it needs (checked live), its settings, then connect or sign in. Hosted servers sign in through your browser (`mcp-remote`), need no sign-in at all, or take an API key; the sheet says which.
- **Setup check and one-click installs.** Node.js, uv and Docker are detected. Install uses winget, then Chocolatey; with neither, you choose PowerShell (official script) or the download page. The first-run screen offers uv and Docker too.
- **Found on this PC.** Programs with a template (Blender, Godot, VS Code, OBS, Chrome, Brave, Telegram…) are listed first with a Set up button.
- **How MCP servers work** explained in the sheet itself.

### Your own API key
- **Check which models work.** After you add a provider, every chat model gets one tiny request: *Works*, *Not available for this key*, *Rate-limited* or *Busy*. Models your key cannot use are hidden from the picker.

### Fixes and security
- MCP servers launched through `.cmd` shims (npx, uvx) now get every argument quoted, so a URL or setting containing `&` or `|` cannot start a second command. Unsafe characters (`"`, `%`, line breaks) are refused; hosted URLs are validated.
- OAuth client secrets for "your own app" sign-ins are kept in a file, never on a command line.
- Hosted MCP servers that block unknown clients (403) now work: the app sends its own User-Agent.
- MCP servers no longer open an empty black command window.
- Added servers show their logo and name in the Connectors panel; the details sheet lists each tool with its description.
- A browser sign-in no longer freezes the connector list, waits up to 3 minutes, and says plainly when sign-in was not finished.
- First run: the Arena account check no longer holds up *Get started*.
- Account menu: the oversized arrow and the unstyled expired-session card are fixed.
- CI: the required check is now called **Unit testing**.

### Tests
- New suites for the templates, sign-in types, installers and the cmd quoting; every test passes on Windows. Checked live: 25 MCP servers connected for real, Linear's browser sign-in opened, and with a Gemini key the model called a DeepWiki MCP tool and answered from it.

</details>

<details>
<summary>What was new in v1.7.0</summary>

### Use your own AI: API keys and endpoints
- **Settings → AI providers** adds any provider with its endpoint and key: OpenAI, Google Gemini (AI Studio), OpenRouter, Anthropic (Claude), xAI (Grok), Groq, DeepSeek, Mistral, Qwen (Alibaba Cloud), Kimi (Moonshot), Z.ai (GLM), OpenCode Zen, Cerebras, Hugging Face, SambaNova, Vercel AI Gateway, Together, Fireworks, NVIDIA NIM, Perplexity, a local **Ollama** or **LM Studio**, or any **custom OpenAI-compatible** server. **Test** lists the models before you save; keys are encrypted on this computer and never shown again.
- Every model shows what it can do: **Can edit files** (tool calling), **Chat only**, **Vision**, and its **context window** (for example 1M for Gemini). **Check tools** sends one tiny request and records whether that model really calls tools.
- Your models appear in the Direct model picker with their logo. Tool-capable models come first.
- **First start asks** how you want to use the app: *Continue with Arena.ai* or *Use my own API key*. Switch any time in Settings → AI providers.

### Arena.ai and your own keys never mix
- Two modes: **Arena.ai account** or **My own API keys**. In own-key mode the app never talks to arena.ai: no sign-in needed, Arena chats and the Arena usage bar are hidden, and only Direct mode is available. In Arena mode your provider models are hidden and cannot be sent to.
- Own-key chats are stored apart (`source: byok`), belong to no Arena account, and a chat stays on the side it started on: an Arena chat cannot switch to a provider model or the other way round.

### Own-key chats that can work on your files
- With **Workspace Sync** on and a tool-capable model, the model gets native tools: list, read, search, write, edit, mkdir, delete, run commands (with live output and background servers), all under the same permission modes and Undo checkpoints as the Local Agent.
- Your **MCP connectors** are offered as tools too, so Gemini, GPT, Claude or a local model can drive x64dbg, Blender, Godot and the rest.
- It only acts when asked: "hi" gets a normal answer, never files or `npm install`.
- **Skills**: save a `SKILL.md` in Settings → AI providers (or keep one in the project's `.arena/skills` / `.claude/skills`), then start a message with `/skill-name` to use it. With tools on, the model can also load skills by itself. `AGENTS.md` and `MEMORY.md` reach the model like in the Local Agent.
- After each reply: tokens used (in/out), the model's context window, and the provider's rate-limit headroom and reset time when the provider reports them. **Auto-compact** leaves the oldest messages out of the request when a chat would overflow the context window (the saved chat keeps everything).

### Local OpenAI-compatible API (issue #17)
- Settings → AI providers → **Local OpenAI-compatible API** serves `http://127.0.0.1:20141/v1` (`/models`, `/chat/completions`, streaming and tools) with its own key, so IDEs and tools (Continue, Cline, Open WebUI, scripts using the `openai` package) can use your providers, and Arena's Direct models while you are signed in. Send `X-Session-Id` to keep one Arena conversation per client chat. Loopback only, key required, other Host headers refused.

### MCP, fixed and extended (issue #15)
- **HTTP MCP servers work from the UI.** The connector list used to mark every URL server "not supported"; the Add form now takes a URL (`http://127.0.0.1:3000/mcp`) and sends env lines as HTTP headers.
- **Legacy HTTP+SSE servers** (`/sse` + endpoint event) are supported, as used by x64dbg's plugin and many others.
- Newest protocol negotiated (`2025-06-18`, falls back to what the server speaks) with the `MCP-Protocol-Version` header; an expired session is reopened once instead of failing.
- Event streams are read as they arrive and as UTF-8 (they used to wait for 512 bytes and could garble non-English text).
- **22 new presets** for the programs people connect most: Blender, Godot, Unity, FreeCAD, Ableton Live, Figma Dev Mode, x64dbg, Ghidra, IDA Pro, Windows desktop, Excel, Obsidian, Notion, Jira & Confluence, Chrome DevTools, Context7, Brave Search, PostgreSQL, SQLite, Supabase, Stripe and Home Assistant (31 presets in total).
- `${VAR}` in a connector's arguments can name the connector's own env value, so keys stay out of the visible command line.

### Fixes
- Bypass permissions mode crashed the Local Agent (`KeyError: 'bypassPermissions'`).
- The local API refused to share its port silently with another program (Windows `SO_REUSEADDR`).
- Merged the 1.6.0 hardening and the capability roadmap from #13 and #14 (local files to the sandbox, project tree + editor, workspace auto-refresh, signed releases, Linux/macOS updater).

### Tests
- 65 new tests: providers (validation, key storage, capability detection, OpenAI/Gemini/Anthropic stream parsing incl. split UTF-8 and Gemini's index-less tool calls), own-key chats (mode separation, tool loop, MCP, skills, auto-compact), the local OpenAI API over real HTTP, and MCP transports against fake HTTP and legacy-SSE servers.
- Checked live: Gemini with a real key listed 30 chat models, wrote files into a project folder, ignored "hi", and called x64dbg's `debug_get_state` over MCP (80 tools) through both HTTP and SSE transports.

</details>

<details>
<summary>What was new in v1.6.0</summary>

### After the first 1.6.0 builds: fixes from real use
- **Dropped streams no longer lose the project.** After every Code turn the app asks Arena for the finished project (`/api/evaluation/webdev/<message id>`: every text file with its final content, the image names and the live site link) and brings your folder up to date. This is what fixes "Ready to build" showing locally while the real site was built on Arena.
- **Generated images are fetched while the sandbox still serves them**, as soon as `generate_image` finishes. After Arena deploys, it answers 404 for `/images/...`; the app then tells you which images it could not get instead of failing silently.
- **No more white "Local preview" box in Code mode.** The final `arena.site` link is kept per chat (it survives leaving and coming back). Arena forbids framing that site (`X-Frame-Options: SAMEORIGIN`), so **Preview** opens it in an app window and **Browser** in your browser.
- **Usage meter shows Arena's real number.** It reads Arena's daily-credit meter (`/api/me/pulse`): "N% of today's credits left", when they refresh, and a "Daily limit reached" state. The old bar guessed a percentage and could show 82% on a fresh install.
- **Project files panel and a file editor for Code dialogs.** Code chats now show a collapsible "Project files" tree of the chat's folder above the composer (it refreshes while the sandbox works), and any text file opens in the preview modal with an Edit/Save editor. Saves stay inside the chat's panel folder and are guarded against traversal, sensitive paths, binary content and oversized files.
- **One-click updates come to Linux and macOS.** The updater now picks the right release asset per platform (a one-file build or AppImage - never an installer or .dmg it could not swap in), checks the right executable header (PE/ELF/Mach-O), and replaces the binary with a POSIX swap helper that waits for the app to exit, installs atomically, records the version and relaunches - with the same failure marker as the Windows helper. Checksums and signatures from the previous step work on every platform.
- **Updates can be signature-verified.** When the maintainer pins a release public key (docs/RELEASE_SIGNING.md), the updater requires a detached Ed25519 signature and refuses to install anything that does not verify - a compromised release channel cannot substitute the binary anymore. All updater and media downloads also use a pinned HTTPS transport: one DNS resolve, vetted against private/internal ranges, with the socket pinned to that exact address, so rebinding and redirect tricks cannot reach your network.
- **The workspace tree keeps itself current.** Edits made outside the app (VS Code, builds, git) show up on their own: while the panel is open it polls a cheap folder-change stamp and reloads the tree - expanded folders included - only when something visible changed. Dependency and log folders never trigger refreshes.
- **Missing folder:** if the chosen folder was deleted, you get a clear message to pick another one. New installs default to `Documents\Arena Desktop`.

### About Arena's new daily limit
Arena added a daily credit limit to something that used to be free. Per [Arena's own help page](https://help.arena.ai/articles/3295820808-arena-troubleshooting-daily-usage-limits?lang=en), it is one pool of credits for every feature, your 24 hours start at your first prompt, and it resets after 24 hours. Arena staff have also said that failed generations count as usage. People report hitting the wall after two or three prompts, Battle mode included. Arena is going to lose its fans over this, and this app can do nothing about it: it will not bypass, hide or reset the limit. It only shows Arena's own meter and tells you when the credits are gone and when they come back.

### Code mode saves the whole project
- Arena's starter files (`package.json`, `tsconfig.json`, `vite.config.ts`, `index.html`, `src/main.tsx`, `src/App.tsx`, `src/utils/cn.ts`) are saved next to the files the AI writes, in one folder.
- Images saved under `public/` are downloaded. `cp`, `mv` and `mkdir` from the sandbox are repeated locally.
- `npm install` runs on your PC (automatic in Accept edits and Bypass permissions, asks in other modes, never in Plan mode). Use **Run on this PC** to start the dev server and **Stop** to end it.
- Your own files are never overwritten by Arena's starter files.
- Project files you name in your message (for example an existing `kimi-k3.txt`) are sent to the AI with the message, so it edits your file instead of creating a new one.

### Install and update in one click

<p align="center">
  <img src="docs/screenshots/human-check.png" alt="Arena's human check: the desktop asks you to tick the box, it never ticks it for you" width="480" />
</p>

- **Setup** installs `Arena-Desktop.exe` and an own **`Uninstall Arena Desktop.exe`** into `%LOCALAPPDATA%\Programs\Arena Desktop`. Running Setup again says "You already have the latest version" (Repair) or offers the update.
- **Uninstall** removes the app, shortcuts, the Settings > Apps entry and, if you leave the box ticked, your chats, settings and saved sign-ins. Code you generated (your project folders) is never deleted.
- **Human check:** when arena.ai shows its "I'm not a robot" box, Arena Desktop pauses the message, brings the arena.ai window forward and resends after you tick it. It never solves the check itself.

- `Arena-Desktop-Setup.exe` installs for your account (Start Menu and optional Desktop shortcut, entry in Settings > Apps, no admin rights).
- When a newer version is released, **Update now** downloads it with a progress bar, checks its SHA-256, closes the app, installs it, reopens it and shows what is new.
- Uninstall can also delete your chats, settings and saved sign-ins. Project folders are never touched.

### Connectors and MCP
- HTTP MCP servers connect (JSON or SSE replies, session ids, custom headers).
- Arena connector sign-in opens your default browser and closes itself when it worked.

### Interface
- Claude Code–style tool rows: orange `✻` while working, green `●` steps with a `⎿` summary, white `●` for the answer.
- Usage shows each Arena limit separately: Chat / Code / Direct / Battle and Agent, with remaining count and reset time.

### Build from source
```powershell
python scripts/build.py                 # builds dist/release/ (exe, installer, .sha256)
python scripts/build.py --bump patch    # raise the version first (patch | minor | major)
```
The version lives only in `arena/__init__.py`.

</details>

<details>
<summary>What was new in v1.5.0</summary>

### Reliability fixes (after 1.5.0)

- **Chats stay apart.** A reply keeps the folder it started in, opening a chat switches back to its folder, and an approval request shows only in its own chat.
- **No double sends.** When the connection drops after arena.ai took a message, the app reads the reply from arena.ai's copy of the chat instead of sending the prompt again. Sending twice used up arena.ai's per-chat token limit.
- **Clear errors.** A full arena.ai session, an "I'm not a robot" check and an arena.ai outage (from status.arena.ai) are named as such. Text chats continue in a fresh session when one fills up.
- **Run on this PC.** The ▶ button in the Workspace panel installs a Code-mode project's packages, starts its dev server, shows the address and stops it on request. Dev servers the agent starts show their address in the chat.
- Cleaner text between tool steps, and Refresh from Arena fixes replies that were cut off or glued together.
- **Account menu.** The menu shows who is signed in, then the saved accounts to switch to. Switching, signing out and signing in with cookies show each step as it happens.
- **Old chats read like new ones.** Chats from before 1.5 show their tool calls as rows with their output, instead of raw tags, and Code-mode steps keep their output.
- **Chats stay in place.** Opening or importing a chat no longer moves it to the top of the list.
- **Previews open in the app.** The Preview button on a live site opens the app's preview window. Before, an error sent it to the web browser instead. Closing the window only hides it.
- **arena.ai outages are shown.** The app reads status.arena.ai. When arena.ai reports trouble, a bar at the top names the problem and links to the status page. While arena.ai fails, the sign-in check no longer says your session expired. Settings → About → Quick diagnostics has a new "Arena.ai service status" row, and failed checks now show why. The encryption check no longer always fails.

### Arena Agent files land on your computer

With Workspace Sync on, every file the Arena Agent writes, edits or deletes in arena.ai's cloud workspace is copied into your chosen folder as it happens. This covers its file tools and `cat > file << 'EOF'` heredocs in shell commands. It asks once per chat, follows the permission mode, and never overwrites or deletes a file you changed on this computer. Dependency folders (`node_modules`, `.git`) are skipped. An HTML file it saves gets a live local preview.

### Site previews

Preview links are now `/preview/<key>/index.html`, using a read-only key separate from the API token. Linked CSS, JS and images load too, and "Open preview" no longer ends in `Missing or invalid API token`. arena.site links from Arena (Code mode and Agent) show as a "Live site" card with Preview, Copy link and Browser. In the desktop app, Preview opens its own WebView2 window: arena.site pages refuse to load inside frames, so an in-page iframe cannot show them.

### Smaller fixes

- Opening a chat no longer pulls Arena's copy of your injected memory, tool guide and tool results into it. Those used to show up as extra turns, so chats looked mixed together. Opening a chat no longer moves it to the top of the list.
- Cold start shows "Connecting to arena.ai…" with your saved account, then loads history and models by itself. You no longer need to refresh.
- Chat titles Arena copied from the injected guide ("[Arena Desktop] The user is…", "[System] You are Arena CLI…") are replaced by a summary of your first message.
- The first-run setup checks your account against the Direct model list. Battle mode has no model list, so the old check was wrong.
- Connectors: Arena connectors and local MCP servers are separate groups, and `mcp.json` sits next to the local group.
- The message jump control stays inside the chat column and no longer duplicates "back to bottom".
- Tests run against a temporary config folder (`ARENA_CONFIG_DIR`). They used to add fake accounts to the real `~/.arena-personal`.

### Claude Code–style tool rows

Agent tool calls render as compact terminal rows instead of boxed cards: `● Bash(npm install && npm run build)` with the result underneath (`⎿ added 214 packages…`). Green dot = done, red = failed (with the exit code), amber = waiting for your approval, blinking = running. Long output folds to 4 lines with "+N lines (click to expand)"; reads, listings and searches show a one-line summary ("Read 120 lines", "Found 8 matches"); edits show a coloured diff. Arena Agent's JSON tool input/output (`{"command": …}`, `{stdout, exitCode}`) is unwrapped into the same format. The header status reads `✻ Running command… 12s` / `✻ Thinking… 3s`, and the tool input and output are now saved in chat history, so reopened chats keep them.

### Run npm / cmd commands on your computer

In Agent mode with a local folder, `run_cmd` now supports full shell syntax through `cmd.exe` (or `/bin/sh`): `npm install && npm run build`, pipes, redirects and `%VAR%`. Output streams live into the tool row while the command runs, and Stop kills the whole process tree. Dev servers and watchers can run in the background (`<background>true</background>`): the agent gets the first output and the local URL, the process keeps running, and `stop_cmd` (or closing the app) ends it. Package managers and builds get a 180 s silence limit instead of 30 s.

Safety: a command that uses shell syntax or inline code (`-c`, `-e`, `--eval`) is never auto-approved. You confirm each one, even after "Allow such actions in this session" and in every permission mode. Catastrophic commands stay blocked.

### Usage bar

Live usage indicator above the composer shows how much of your daily arena.ai limit is used. Piggybacks on ratelimit headers — zero extra API calls. Three color states: blue (normal), amber (70%+), red (90%+). Reset countdown shows when limits refresh.

### Typewriter loading phrases

The typewriter animation ("asking Terry", "beam searching", etc.) now reliably shows during the loading window before text arrives, with a minimum 1.8s display window to prevent flicker. The animation used to stop before typing a single letter (it checked that it was on the page before it had been attached); it now survives the chat re-rendering on every stream event.

### Modular JS codebase

`app.js` split from one 11,316-line file into 14 source modules in `js/`, each under 1,500 lines. Concatenated into `app.js` by `python scripts/build-js.py`. Same IIFE, zero runtime change. Only the frontend is split so far: the backend `arena/web/app.py` (about 8,000 lines: Flask routes, chat and agent loops, the Arena Agent stream, uploads, workspace) is still one module, and splitting it into smaller files is planned for the next release.

</details>

<details>
<summary>What was new in v1.4.0</summary>

- Shell builtins (`echo`, `dir`, `ver`) now work in the terminal
- 8 security findings patched from a full code audit
- 46 feature tests + 22 security verification tests all pass
- **CRITICAL:** Settings import filtered — crafted settings files can no longer inject `permission_mode` or `gateway_auto`
- **HIGH:** Upload and workspace panel block sensitive dirs (`.git/`, `.ssh/`, `.env/`)
- **MEDIUM:** SSRF hardened, terminal scoped to workspace, agent symlink check added
- **LOW:** Error messages sanitized

</details>

<details>
<summary>What was new in v1.3.0</summary>

- **Workspace file reading** — AI models can read, list, browse files in workspace
- **Typewriter loading animation** — 30 random phrases with typing/erasing effect
- **Rate limit reference** — all 8 known arena.ai rate limits documented in Settings
- **Chat replay fixed** — system prompts filtered from visible messages
- **Send button arrow** — missing CSS class fixed
- **About dialog logo** — colosseum logo instead of star
- Upload endpoint unblocked, caps enforced, null bytes stripped, preview CSP updated

</details>

<details>
<summary>22 findings fixed in v1.2.0</summary>

- `/api/token` removed — secret injected via `<meta>` tag instead
- DPAPI encryption for cookies and credentials (Windows; other platforms planned)
- Agent sandbox blocks `.ssh`, `.aws`, `.gnupg`, `.env`, `.git`, NTFS ADS, symlink escapes
- `contracts.json` locked to existing API path keys only
- SVG data-URI XSS blocked (raster-only)
- "Always allow" resets per chat
- Automations locked to plan mode
- Per-launch API token on all `/api/*` endpoints
- Workspace scoped to projects directory
- Settings allowlist
- Inline code blocking on agent commands
- `shell=False` on all subprocess calls
- `/api/terminal` hardened — `shell=False`, `shlex.split`, 30s timeout, workspace-scoped, token-gated
- Security headers on index and static routes

</details>

> [!NOTE]
> Report issues on the [issues page](https://github.com/PlayzAe/arena.ai-desktop/issues).

## Download

Every build is on the [releases page](https://github.com/PlayzAe/arena.ai-desktop/releases/latest).

| Platform | Download | Notes |
| --- | --- | --- |
| Windows 10 / 11 | `Arena-Desktop-Setup.exe` | Installer with shortcuts and one-click updates. Requires Edge WebView2 (built into Windows 11). |
| Windows 10 / 11 | `Arena-Desktop.exe` | Portable single file. The in-app updater downloads this one. |

If Windows SmartScreen warns: click **More info → Run anyway** (the EXE is not code-signed).

## What it does

- **Every arena mode in-app** — I built in Battle, Side by Side, Direct, and Agent Mode so you don't need a browser tab.
- **Every modality** — Text, Image, Web Search, Code, Video, Auto (same rules as the website).
- **Workspace Sync** — models can list, read, write, edit files and run commands in a folder you choose, under a permission mode you control.
- **Files land on your PC** — files the Arena Agent writes in its cloud sandbox are copied into your folder as it works, and `arena.site` links open in an in-app preview.
- **MCP servers + Arena connectors** — local MCP servers (presets, JSON, CLI) and official Arena connectors with per-connector toggles.
- **Multi-account** — switch arena.ai accounts in one click, parallel chats, local + cloud history.
- **Agent Gateway** — the genuine Arena Agent can use your local MCP servers and workspace folder through a pairing-protected tunnel.
- **Sub-agents, plan approval, memory, automations, compact context, undo.**

## How it works

```
┌──────────────── Arena Desktop (pywebview / WebView2) ────────────────┐
│  Single-page UI  ──►  local Flask API + SSE streaming  (arena/web/)  │
│                              │                                       │
│        ┌─────────────────────┼──────────────────────┐                │
│        ▼                     ▼                      ▼                │
│  arena.ai engine      native Arena Agent     local tool loop         │
│  (hidden window,      (agentic API,          (arena/agent.py +       │
│   real account)        resumable)             MCP connectors)        │
└──────────────────────────────────────────────────────────────────────┘
```

| Module | Role |
| --- | --- |
| `arena/desktop.py` | Native window shell (pywebview + WebView2) |
| `arena/web/app.py` | Flask API, SSE streaming, chat orchestration, accounts |
| `arena/web/static/` | The whole UI (HTML/CSS/JS) |
| `arena/web/static/js/` | JS source modules (14 files, each <1500 lines) |
| `scripts/build-js.py` | Concatenates js/ parts into app.js |
| `arena/engine.py` | Hidden arena.ai window for signed-in requests |
| `arena/native_agent.py` | Native Arena Agent protocol |
| `arena/agent.py` | Local tool loop: parsing, execution, permissions |
| `arena/connectors.py` | Local MCP server manager |
| `arena/permissions.py` | Permission modes and per-chat approval broker |

## Repository layout

```
Arena-Desktop/
├── arena/                  # application package
│   ├── web/                # Flask backend + static UI
│   └── tools/  ui/         # CLI-era tools and terminal UI
├── assets/                 # icon and logos
├── docs/                   # screenshots
├── scripts/                # build verification
├── tests/                  # pytest suites (unit/API + browser UI)
├── arena-cli.spec          # PyInstaller spec → Arena-Desktop.exe
├── requirements.txt
├── START_ARENA_DESKTOP.bat # one-click source launcher
├── CONTRIBUTING.md        # how to claim an issue and open a PR
├── KNOWN_ISSUES.md
├── HANDOFF.md
└── SECURITY_AUDIT.md
```

## Run from source

1. Install **Python 3.11+** and the Edge WebView2 Runtime.
2. Double-click **`START_ARENA_DESKTOP.bat`** — creates `.venv`, installs deps, opens the app.

Or manually:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m arena.desktop
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests --ignore=tests/test_ui_browser.py   # unit/API
$env:RUN_BROWSER_TESTS=1; .\.venv\Scripts\python.exe -m pytest tests/test_ui_browser.py  # UI (demo mode)
```

The UI tests need `pip install playwright` and `python -m playwright install chromium` once.

## Troubleshooting

- **SmartScreen warning**: click More info → Run anyway.
- **429 rate limit**: arena.ai's daily/per-modality cap, not the app. I show you which limit hit and when it resets.
- **Human check popup**: complete it manually in the Arena window.
- **Logs**: `%USERPROFILE%\.arena-personal\desktop.log`

## Roadmap: macOS and Linux

Arena Desktop is Windows-only right now because it depends on WebView2. I want to bring it to macOS and Linux — the backend (Flask + SSE) is platform-agnostic, so the main work is swapping the pywebview/WebView2 shell for something cross-platform (e.g. webview bindings for GTK/Cocoa, or an Electron shell). The DPAPI encryption layer would also need a platform-specific backend (Keychain on macOS, Secret Service on Linux).

An independent researcher already did a thorough code review and started building a separate Linux client (Wayland/KDE, Native Messaging + browser extension). Their security audit helped shape several of the v1.2.0-beta fixes. I don't have their contact info but want to publicly thank them for the work — if you're reading this, reach out so I can credit you properly.

The updater is already cross-platform (download, verify and a swap helper per OS), so a port gets self-update for free. If you're interested in helping with a port, PRs are welcome. The architecture section above shows what needs to change.

## Limitations

- **Windows only** — WebView2 dependency. macOS and Linux are on the roadmap.
- **Arena's limits apply** — daily caps, rate limits, new-account video gate. The app shows you which limit hit and when it resets, but I can't lift them.
- **Human checks stay manual** by design.
- **Code mode uses arena's sandbox**, not your machine. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
- **Not code-signed** — SmartScreen will warn on first run.

## Why Arena probably won't ship an official desktop app

Based on Arena's [Terms of Use](https://help.arena.ai/articles/5629909088-terms-of-use) (last updated February 2026):

**Do they sell your data?** Not directly, but close. Section 3.3 grants Arena a perpetual, irrevocable, worldwide, sublicensable license to use everything you type — inputs and outputs — for "marketing and promotional purposes" and to "develop, enhance, evolve and improve" their products. Section 3.4 adds that your content goes to third-party AI providers who "may not be required to maintain the confidentiality" of it. Your conversations are training data.

**Five reasons an official desktop client is unlikely:**

1. **They're a benchmarking platform, not a productivity tool.** Arena exists to compare AI models side by side and collect votes for their leaderboard (§1). A desktop app built for daily use would compete with their own AI provider partners.

2. **They need your data on their servers.** The perpetual, sublicensable license to Your Content (§3.3) — including for labeling, training, and marketing — depends on server-side collection. A desktop client that caches locally or skips telemetry would undermine their data pipeline.

3. **They don't control the AI services.** Section 10.1.3 disclaims all responsibility for AI output, operation, and security. They're a routing layer, not a provider. Maintaining native desktop code for 400+ models they don't own is high cost with no revenue upside.

4. **The service is free with no business model yet.** Section 8: "Company currently offers the Service free of charge." No revenue means no budget for desktop engineering, testing, code signing, or platform-specific support.

5. **Their TOS bans programmatic access.** Section 5(vi) prohibits accessing "the Services through programmatic or automated means." They want you on the website where they control the experience, collect votes, and track usage.

This is why community clients like this one exist.

### Is this project violating Arena's TOS?

No. Arena Desktop does **not** violate Arena's Terms of Use:

- **No programmatic or automated access (§5(vi)).** Arena Desktop embeds the actual arena.ai website inside a WebView2 browser window. It does not scrape APIs, auto-query models, or bypass any endpoint. Every request goes through the same web interface a normal browser uses.
- **No leaderboard manipulation (§5(ii)).** The app does not submit votes, influence rankings, or interact with the leaderboard in any automated way. You vote manually, same as on the website.
- **No bot or crawler activity (§5(vii)).** There is no scraping, spidering, or automated data extraction. The app renders the same pages your browser would.
- **Human checks stay manual by design.** When arena.ai presents a CAPTCHA or verification, you complete it yourself in the embedded window. The app never solves or bypasses these.
- **Your account, your responsibility (§2.4).** You sign in with your own arena.ai credentials. The app adds local tools on top (workspace sync, MCP servers, multi-account switching) but never modifies what arena.ai sees or sends on your behalf beyond what you initiate.

Arena Desktop is a browser wrapper with local developer tools — the same class of software as any Electron-based web app. The TOS targets bots, scrapers, and vote manipulators, not desktop clients that render the website as-is.

## Translations

The UI is English-only right now. I'd love help translating it to other languages — if you're interested, open a PR or reach out on Discord. Priority languages: Spanish, Portuguese, Chinese, Japanese, Korean, French, German, Russian, Arabic and Hindi, but any language is welcome.

## Contributing

Pull requests are welcome, but **one person works on one issue at a time** so two people never build the same thing. Before you write code:

1. **Find an issue.** Open issues with no assignee are free: [unclaimed issues](../../issues?q=is%3Aissue+is%3Aopen+no%3Aassignee). Issues with an assignee are taken: [claimed issues](../../issues?q=is%3Aissue+is%3Aopen+-no%3Aassignee). Don't work on those.
2. **Claim it.** Comment `I'm working on this` on the issue and wait until a maintainer assigns it to you. No issue yet for your idea? Open one first (Bug report or Feature request).
3. **One PR per issue.** Branch from `main`, write `Closes #<number>` in the PR, and keep unrelated changes out.
4. **Tests must pass.** The **Unit testing** check runs every test on Windows and Linux.

A claim with no update for 7 days is released so someone else can pick it up. Using an AI agent? Point it at [CONTRIBUTING.md](CONTRIBUTING.md) first: it has the same rules plus what the agent must not touch.

## Credits & license

Built by [PlayzAe](https://github.com/PlayzAe) and contributors. Major contributions from [Maxusimlive](https://github.com/Maxusimlive) on the desktop UI, chat system, workspace features and native Arena Agent integration. Thanks to the anonymous Linux researcher whose independent security audit shaped several of the v1.2.0-beta security fixes.

Released under the [MIT License](LICENSE). Not affiliated with Arena AI Inc.

## Contact

[![Discord](https://img.shields.io/static/v1?label=Discord&message=%40playzae&color=5865F2&style=flat-square&logo=discord&logoColor=white)](https://discord.com)

DMs open — `@playzae`. For bugs and features: [GitHub Issues](../../issues).

[![Star History Chart](https://app.repohistory.com/api/svg?repo=PlayzAe/arena.ai-desktop&type=Date&background=0D1117&color=f8d862)](https://app.repohistory.com/star-history)
