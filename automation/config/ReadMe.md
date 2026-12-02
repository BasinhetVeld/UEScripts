
This folder contains examples for build scripts. Please check each .example file to see where the specific script is expected to be placed - for example, project.config should be in this folder, but other configs like build_and_push_to_cgi.config should be stored in <ProjectDir>/Config/automation

## Unreal Engine selection

Edit `[UnrealEngine]` → `installs` in `project.config` to populate the **Unreal Engine** dropdown in `package.py`. The setting is a JSON list of `[name, path]` pairs. Use unique names and point each path at the folder that contains `Engine`. Use forward slashes or doubled backslashes in Windows paths. Relative paths are based on the directory containing `project.config`.

The packager selects the first entry on launch. For a source checkout, complete Unreal's setup and build the Win64 editor before packaging. The packager uses the selected engine's `RunUAT.bat` and `UnrealEditor-Cmd.exe`. When `Engine/Build/InstalledBuild.txt` exists, it enables installed-build flags. With a source checkout, it lets Unreal Automation Tool compile as needed and runs `BuildCookRun` with `-build`.

The Android and CGI scripts still use `[Paths]` → `ue_root`. `package.py` also uses that path when `[UnrealEngine]` is absent.
