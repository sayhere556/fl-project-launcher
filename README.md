# FL Project Launcher

Create named FL Studio projects on Windows from your own templates. Choose Solo Beat, Collab, Vocals or Self Prod. The launcher copies the template, renames the project folder and FLP, and opens it in FL Studio.

**Automatic imports move audio.** Collab takes the newest supported loop. Vocals and Self Prod take the newest instrumental. Use dedicated intake folders. The launcher verifies the copy before removing the original. Use `--keep-source` to keep both copies.

## First run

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

Back up `Config/ProjectCounter.sqlite3` with your projects. Losing this file resets the sequence. Deleting a project never lowers the counter. Previews and cancellations do not reserve numbers. A failed copy can leave a gap.
