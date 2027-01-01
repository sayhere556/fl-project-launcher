# FL Project Launcher

Create named FL Studio projects on Windows from your own templates. Choose Solo Beat, Collab, Vocals or Self Prod. The launcher copies the template, renames the project folder and FLP, and opens it in FL Studio.

## Windows app

Download **FL-Project-Launcher.exe** from the latest GitHub release for 64-bit Windows. No Python installation is required. The executable is unsigned. You need FL Studio configured to open FLP files.

1. Run the downloaded EXE. It installs a per-user copy and adds missing Start Menu shortcuts. Open Settings, enter your producer name, and select your production folder. Save settings to create missing folders.
2. In **Settings → Choose templates**, choose **FLP** to copy just one project file or **Folder** to include all assets in a dedicated folder. Select **Apply to settings**, then **Save settings**. **Auto** restores the defaults below. A Self Prod override takes priority when Vocals detects self-production. For automatic templates, use **Open templates** and place one main FLP in each folder you need.

| Folder under Templates | Used for |
| --- | --- |
| year-month-date | Solo Beat |
| year-month-date-lab | Collab |
| year-month-date-rec | Vocals and Self Prod fallback |
| year-month-date-ARTIST | Optional artist-specific recording template |

3. Use **Open artist lists and counter** to edit Collaborators.txt and RecordingClients.txt, one name per line. These lists are optional.
4. Choose a project mode. To open one directly, add `solo`, `lab`, `vox` or `self` after the quoted EXE path in a Windows shortcut. Use `--settings` to open settings.

## Automatic titles

Click a project shortcut to get a title automatically. Open **FL Project Launcher > Settings > Edit word bank in Notepad**. Save one title per line in UTF-8. The next launch reads your changes. There are 150 starter titles. Lines starting with # or ; are comments. Use valid Windows names of up to 72 characters and avoid reserved tokens such as prod, vox, BPM, V2 or VX.

The launcher randomly chooses among the least-used titles in your Projects folder. Even a one-line bank works because the counter keeps filenames distinct. Your own credited loop versions keep their title or legacy ID. External loops receive a fresh project title while the audio keeps its original title and credits. Source users can edit WordBank.txt next to project.py.

## Import audio

Copy one local audio file in Explorer with **Ctrl+C** or **Copy as path**, then launch Collab, Vocals or Self Prod. The EXE automatically copies supported audio from the clipboard, leaving the original in place. Until you copy something else, the same audio can be imported again. Enable **Ask before importing clipboard audio** in Settings for a confirmation prompt. **Yes** copies the file and preserves the original. **No** checks the optional folder instead. **Cancel** stops the launch. Disable **Check clipboard first** in Settings to skip clipboard checks. Solo Beat never reads the clipboard.

For example, `night sky 149 Gb Minor -50c prod guest + duo.mp3` works without renaming. An omitted date defaults to today. Signed two- or three-digit offsets after a key are treated as cents. Use an explicit suffix for smaller offsets like `+2c`. Loops require key, BPM and producer credits.

**Folder fallback** uses the newest supported file in Loops for Collab or Instrumentals for recording. Create these folders only if you want queues. With neither input, use the normal picker or Self Prod template. Uncheck **Keep original audio from intake folders** to move queued files after verification. Source scripts move folder imports by default unless given `--keep-source`. Use `--clipboard` for an explicit clipboard import, `--skip-import` to bypass both inputs, or `--template` to override the template for one launch.

The EXE, settings.json and WordBank.txt live in `%LOCALAPPDATA%\Programs\FL Project Launcher`. Run the new download to update. Existing titles and settings are kept. When upgrading, select your existing production folder and alias. Old script shortcuts still run the old code, so repoint them to the EXE. No personal projects, templates or settings are bundled.

## Optional source workflow

To build the EXE yourself, install Python with Tk on Windows, run `python -m pip install pyinstaller==6.22.3` in a virtual environment, then run `build.cmd`. The executable is in `dist`. Run `python -m unittest` for the full test suite.

To use the original scripts directly, follow these steps.

1. Install Python 3.10+ with Tk and the Windows Python launcher. Associate FLP files with FL Studio.
2. Run **Run Tests.cmd** before customizing. The tests use temporary projects and the example alias.
3. Set `DEFAULT_PRODUCER` in `project.py` to your alias and adjust `DEFAULT_ROOT` if needed. Keep personal settings out of commits.
4. Create the folders described in [START HERE](START%20HERE.txt) and add your own FLP templates. No projects, audio or artist lists are bundled.
5. Preview with `py -3 project.py solo --dry-run`. Then open **Project Menu.cmd** or run **Install Shortcuts.cmd** for desktop shortcuts.

## Recording credits

Selecting only yourself with no instrumental produces `vox demo`. An instrumental credited solely to you produces `vox demo self prod`. Other producer credits are preserved. The separate Self Prod command explicitly sets both roles.

See [the guide](START%20HERE.txt) for filename examples, version rules and command-line options.

## Project counter

New folders and FLPs use names like `2027-01-01 0001 Golden Hour prod demo`. Each new project, including a new version, takes the next number across all four modes in the same production root. Existing projects stay unchanged. Numbers expand beyond 9999.

Edit `Config/ProjectCounter.txt` in Notepad between launches. It stores the **last number used**. Set it to `0000` for project `0001` or `0041` for `0042`. The first project creates the file automatically. Back it up with your projects. Deleting it or lowering the value can reuse numbers.

Upgrading from v1.1.0? Keep your existing production root and rerun **Install Shortcuts.cmd** if you installed desktop shortcuts. When the text file is absent, the launcher reads the old database and continues from its last number. It leaves the database unchanged. Use only the new launcher after upgrading.

Deleting a project never lowers the counter. Previews and cancellations do not reserve numbers. A failed copy can leave a gap.


## Audio naming schema

Use `YYYY-MM-DD NNNN Title TempoNumber Key Major|Minor [signed cents] prod Producer`.

Example `2027-01-01 0641 new year same shit 152 F Minor -50c prod demo.wav`.

The counter and detune are optional for imported audio. Detune follows the key. Use `+25c` or `-50c` for cents. Omit it for concert pitch. The launcher accepts older key-first files and writes tempo number, key, detune in that order. Producer credits can be joined with ` + `. Project folders omit musical metadata.

The tempo number appears without the literal BPM label in filenames. Older files with BPM are accepted and normalized on import.
