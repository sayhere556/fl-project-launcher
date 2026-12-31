# FL Project Launcher

Create named FL Studio projects on Windows from your own templates. Choose Solo Beat, Collab, Vocals or Self Prod. The launcher copies the template, renames the project folder and FLP, and opens it in FL Studio.

## Windows app

Download **FL-Project-Launcher.exe** from the latest GitHub release for 64-bit Windows. No Python installation is required. The executable is unsigned. You need FL Studio configured to open FLP files.

1. Save the EXE somewhere permanent. Open it, enter your producer name, and select your production folder. Save settings to create missing folders.
2. Choose **Open templates**. Copy your own FL Studio project into each template folder you need. Put one main FLP in each, preferably named after its folder.

| Folder under Templates | Used for |
| --- | --- |
| year-month-date | Solo Beat |
| year-month-date-lab | Collab |
| year-month-date-rec | Vocals and Self Prod fallback |
| year-month-date-ARTIST | Optional artist-specific recording template |

3. Use **Open artist lists and counter** to edit Collaborators.txt and RecordingClients.txt, one name per line. These lists are optional.
4. Choose a project mode. To open one directly, add `solo`, `lab`, `vox` or `self` after the quoted EXE path in a Windows shortcut. Use `--settings` to open settings.

**Automatic imports** use the newest supported file in Loops for Collab or Instrumentals for recording. The EXE keeps originals by default. Uncheck **Keep original audio after import** to remove the source after a verified copy. Use dedicated intake folders. The source scripts move imports by default unless given `--keep-source`.

Settings are stored per user in `%LOCALAPPDATA%\FL Project Launcher\settings.json`. When upgrading, select your existing production folder and alias. Old script shortcuts still run the old code, so repoint them to the EXE. No personal projects, templates or settings are bundled.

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

New folders and FLPs use names like `2027-01-01 0001 adF22vfk prod demo`. Each new project, including a new version, takes the next number across all four modes in the same production root. Existing projects stay unchanged. Numbers expand beyond 9999.

Edit `Config/ProjectCounter.txt` in Notepad between launches. It stores the **last number used**. Set it to `0000` for project `0001` or `0041` for `0042`. The first project creates the file automatically. Back it up with your projects. Deleting it or lowering the value can reuse numbers.

Upgrading from v1.1.0? Keep your existing production root and rerun **Install Shortcuts.cmd** if you installed desktop shortcuts. When the text file is absent, the launcher reads the old database and continues from its last number. It leaves the database unchanged. Use only the new launcher after upgrading.

Deleting a project never lowers the counter. Previews and cancellations do not reserve numbers. A failed copy can leave a gap.
