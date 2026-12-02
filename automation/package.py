import os
import shutil
import subprocess
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from common.automation_common import bring_console_to_front, find_uproject, get_project_root, load_ue_installs

@dataclass(frozen=True)
class PackagingContext:
    uproject_file: Path
    engine_root: Path

    @property
    def uat_path(self) -> Path:
        return self.engine_root / "Engine" / "Build" / "BatchFiles" / "RunUAT.bat"

    @property
    def editor_path(self) -> Path:
        return self.engine_root / "Engine" / "Binaries" / "Win64" / "UnrealEditor-Cmd.exe"

def build_command(
    context: PackagingContext,
    build_config: str,
    output_dir: str,
    platform: str
) -> str:
    args = [
        f'"{context.uat_path}"',
        f"-ScriptsForProject=\"{context.uproject_file}\"",
        "Turnkey",
        "-command=VerifySdk",
        f"-platform={platform}",
        "-UpdateIfNeeded",
        "-EditorIO",
        "-EditorIOPort=55930",
        f"-project=\"{context.uproject_file}\"",
        "BuildCookRun",
        "-nop4",
        "-utf8output",
        "-cook",
        f"-project=\"{context.uproject_file}\"",
        f"-target={context.uproject_file.stem}",
        f"-unrealexe=\"{context.editor_path}\"",
        f"-platform={platform}",
        "-stage",
        "-archive",
        "-package",
        "-build",
        "-pak",
        "-iostore",
        "-compressed",
        "-prereqs",
        f"-archivedirectory=\"{output_dir}\"",
        f"-clientconfig={build_config}"
    ]

    installed_build_marker = context.engine_root / "Engine" / "Build" / "InstalledBuild.txt"
    if installed_build_marker.is_file():
        args.extend(["-installed", "-nocompile", "-nocompileuat"])

    return " ".join(args)

def move_packaging_includes(context: PackagingContext, output_dir: str):
    source_dir = context.uproject_file.parent / "Script" / "PackagingIncludes"
    output_dir = Path(output_dir)
    
    if not os.path.exists(source_dir):
        print(f"[Packaging] No PackagingIncludes found at {source_dir}, skipping.")
        return

    for item in source_dir.iterdir():
        dest_item = output_dir / item.name
        try:
            if item.is_dir():
                for sub_item in item.rglob("*"):
                    rel_path = sub_item.relative_to(item)
                    target_path = dest_item / rel_path
                    if sub_item.is_dir():
                        target_path.mkdir(parents=True, exist_ok=True)
                    else:
                        target_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(sub_item, target_path)
            else:
                dest_item.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest_item)
        except Exception as e:
            print(f"Failed to copy {item} to {dest_item}: {e}")


def run_packaging(command: str, context: PackagingContext, output_dir: str) -> None:
    bring_console_to_front()
    print(command, flush=True)
    subprocess.run(command, shell=True, check=True)
    move_packaging_includes(context, output_dir)
    
def preinstall_pixelstreaming(context: PackagingContext, output_dir: str):
    print("Pre-installing pixel streaming web-servers")
    project_root = os.path.join(output_dir, "Windows", context.uproject_file.stem)
    webservers_dir = os.path.join(project_root, "Samples", "PixelStreaming", "WebServers")
    get_ps_servers = os.path.join(webservers_dir, "get_ps_servers.bat")
    ps_setup_script = os.path.join(os.path.dirname(__file__), "utils", "prebuild_ue_ps_servers.bat")
    ps_ue_scripts_location = os.path.join(webservers_dir, "SignallingWebServer", "platform_scripts", "cmd")
    symbolic_links_script = os.path.join(os.path.dirname(__file__), "utils", "MaterializeSymbolicLinks.ps1")
    
    if not os.path.exists(get_ps_servers):
        print("No pixel streaming content detected, skipping.")
        return
  
    print("Fetching Pixel Streaming web-servers...")
    try:
        # .bat needs shell=True on Windows
        subprocess.run(get_ps_servers, shell=True, check=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"get_ps_servers.bat failed with exit code {e.returncode}") from e
    
    
    try:
        print("Installing workspace dependencies (npm ci --workspaces)...")
        subprocess.run(["npm.cmd", "ci", "--workspaces"], cwd=webservers_dir, check=True)
        
        print("Pre-installing web servers")
        subprocess.run([ps_setup_script, ps_ue_scripts_location], check=True)
        
    except FileNotFoundError as e:
        raise RuntimeError("npm.cmd not found on PATH") from e
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"npm ci failed with exit code {e.returncode}") from e
        
    
    
    print("Materializing symlinks/junctions for portability...")
    # Prefer Windows PowerShell; if missing, try PowerShell 7 (pwsh)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", symbolic_links_script, "-StartPath", webservers_dir],
            check=True
        )
    except FileNotFoundError:
        # Retry with pwsh
        try:
            subprocess.run(
                ["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", symbolic_links_script, "-StartPath", webservers_dir],
                check=True
            )
        except FileNotFoundError as e2:
            raise RuntimeError("Neither 'powershell' nor 'pwsh' found on PATH") from e2
        except subprocess.CalledProcessError as e2:
            raise RuntimeError(f"MaterializeSymbolicLinks.ps1 failed (pwsh) with exit code {e2.returncode}") from e2
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"MaterializeSymbolicLinks.ps1 failed with exit code {e.returncode}") from e
        
        

def create_ui() -> int:
    root = tk.Tk()
    root.title("Unreal Build Packager")
    root.geometry("1024x540")

    try:
        engine_installs = load_ue_installs()
        project_root = get_project_root()
        uproject_file = find_uproject(project_root)
    except (OSError, RuntimeError) as exc:
        root.withdraw()
        messagebox.showerror("Packager setup failed", str(exc), parent=root)
        root.destroy()
        return 1

    def update_command_preview(*_):
        context = PackagingContext(uproject_file, engine_installs[engine_var.get()])
        output_dir = output_dir_var.get()
        command = build_command(
            context=context,
            build_config=build_config_var.get(),
            output_dir=output_dir,
            platform=platform_var.get()
        )
	
        command_display.configure(state="normal")
        command_display.delete("1.0", tk.END)
        command_display.insert(tk.END, command)
        command_display.configure(state="disabled")
        return command, context, output_dir

    padding_options = {"padx": 10, "pady": 5, "sticky": "w"}

    tk.Label(root, text="Unreal Engine:").grid(row=0, column=0, **padding_options)
    engine_names = list(engine_installs)
    engine_var = tk.StringVar(value=engine_names[0])
    engine_selector = ttk.Combobox(
        root, textvariable=engine_var, values=engine_names, state="readonly", width=35
    )
    engine_selector.grid(row=0, column=1, **padding_options)
    engine_selector.bind("<<ComboboxSelected>>", update_command_preview)

    # Build Config
    tk.Label(root, text="Build Config:").grid(row=1, column=0, **padding_options)
    build_config_var = tk.StringVar(value="Test")
    tk.OptionMenu(root, build_config_var, "Debug", "Development", "Test", "Shipping", command=update_command_preview)\
        .grid(row=1, column=1, **padding_options)

    current_row = 2
    
    # Whether to pre-install pixel streaming (if applicable)
    b_preinstall_pixelstreaming = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="Preinstall Pixelstreaming (if applicable)", variable = b_preinstall_pixelstreaming)\
        .grid(row=current_row, column=1, **padding_options)
    current_row += 1

    # Output Directory
    tk.Label(root, text="Output Directory:").grid(row=current_row, column=0, **padding_options)
    default_output_dir = str(project_root / "Packaged")
    output_dir_var = tk.StringVar(value=default_output_dir)
    tk.Entry(root, textvariable=output_dir_var, width=60).grid(row=current_row, column=1, **padding_options)

    def browse_and_update():
        selected = filedialog.askdirectory()
        if selected:
            output_dir_var.set(selected)

    tk.Button(root, text="Browse", command=browse_and_update).grid(row=current_row, column=2, **padding_options)
    output_dir_var.trace_add("write", update_command_preview)
    current_row += 1

    # Platform
    tk.Label(root, text="Target Platform:").grid(row=current_row, column=0, **padding_options)
    platform_var = tk.StringVar(value="Win64")
    tk.OptionMenu(root, platform_var, "Win64", "Android", "iOS", command=update_command_preview)\
        .grid(row=current_row, column=1, **padding_options)
    current_row += 1

    # Command Preview
    tk.Label(root, text="Command Preview:").grid(row=current_row, column=0, **padding_options)
    command_display = tk.Text(root, width=100, height=10, wrap="word", state="disabled")
    command_display.grid(row=current_row, column=1, columnspan=2, **padding_options)
    current_row += 1

    def execute_packaging():
        try:
            command, context, output_dir = update_command_preview()
            if not context.uat_path.is_file():
                raise RuntimeError(
                    f"RunUAT.bat is missing at {context.uat_path}.\n"
                    "Check the selected engine path in project.config."
                )
            if not context.editor_path.is_file():
                raise RuntimeError(
                    f"UnrealEditor-Cmd.exe is missing at {context.editor_path}.\n"
                    "Build or install the Win64 editor first."
                )

            run_packaging(command, context, output_dir)
            if b_preinstall_pixelstreaming.get():
                preinstall_pixelstreaming(context, output_dir)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            message = f"{engine_var.get()}\n\n{exc}"
            print(f"Packaging failed: {message}")
            messagebox.showerror("Packaging failed", message, parent=root)
            return
        print("Packaging completed!")

    # Run Button
    tk.Button(root, text="Package", command=execute_packaging)\
        .grid(row=current_row, column=1, **padding_options)

    update_command_preview()
    root.mainloop()
    return 0

if __name__ == "__main__":
    raise SystemExit(create_ui())
