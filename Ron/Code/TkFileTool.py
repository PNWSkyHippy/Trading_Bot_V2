import stat
import tkinter as tk
from tkinter import ttk

from quick_tk import QuickApp, ToolView

FILE_ATTRIBUTE_HIDDEN = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0x2)
import argparse
import codecs
import copy
import fnmatch
import io
import os
import queue
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime

from local_functions import (
    Timed,
    bytes_to_str,
    clean_ansi,
    colorize,
    run_magnifyer,
    str_to_bytes,
)

"""
TODO:
** Fix output file location picker ** Done
** add cat file option ** Done
** debug extension filter ** Done
** show hidden toggle ** Done 
** debug max search depth, not workigng at all aymore ** Done
add exlude gkob patern
add limit by filesize w/dropdown list of sizes
add filter by file type
** add execute a command per file found ** Done
** add excecute batch (all files) sent to one command like cat filelist  | wc ** Done
** debug why show tree output  format ignores -m maxdepth in gui mode ** Done
New:
add search for duplicate files with ptions to auto delete exrta, dislay listof dpes foum
add explorer view to the program so you get small large extra large icon represntatiom
  sortable  by groups type es dates etc lke explorer
add scp of file ability, perhaps jus tied to n all around send a file to a pogram with arguments
extend dir option to include all that dir offers. as if were spawning dir just add combobox of switch choices
text edit files, again perhaps just try to send a file to a given program ala notepad++ 
"""

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

class MyFileUtilityTool(ToolView):
    title = "File Processing Utility"

#    def __init__(self):
#        self.itself  = itself
        
    def build_ui(self):
        self.DEBUG = False
        self.p = self.app.caller
        self.onoffs_window = False
        self.choices_window = False 
        # Configure layout (Left Form / Right Console)
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=1)
        self.rowconfigure(0, weight=1)
#        self.configure(bg="navajo white", borderwidth=10, relief="groove")
        self.FILE_TYPES = ["any", "file", "dir", "symlink", "executable", "empty", "socket", "pipe", "char", "block"]
        self.p.output_file_name = "MyFileToolReport"
        self.p.output_file_path = "./"
        self.p.format = "txt"
        self.p.output_file = "./MyFileToolReport"
        # 1. Declare your inputs
        self.form = self.add_form("Settings", parent=self)
        self.form.configure( borderwidth=10, relief="groove")
        self.form.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.form.add_text("filename", "Search Pattern", 
        default=f"{self.p.filename}", on_change=self.do_filename)
        self.form.add_text(
            "grep", "Grep text (blank disables)", default=self.p.grep or "",
            on_change=self.do_grep)
        self.form.add_checkbox(
            "grep_glob", "Use glob rules in grep text (* ? [abc])",
            default=self.p.grep_glob, on_change=self.do_grep_glob)
        self.form.add_file_picker(
                name="directory", label="Seach Location", mode="directory",
                default=f"{self.p.directory}", on_change=self.do_directory)
        self.form.add_button(
            "Show Dir of destination", callback=self.do_showdir, variant="default")
              
 
 #       self.form.add_text("maxdepth", "Max Depth of folders to search", 
 #       default=f"{self.p.maxdepth}", on_change=self.do_maxdepth)
        self.form.add_dropdown("sort_dir", "Sort Direction", ["forward", "reverse"],
                on_change=self.do_sort_dir)
        self.form.add_dropdown("outfile_fomat", "Output File Format",  
        ["None","txt", "csv", "json", "jsonl", "yaml", "yml"],default = "None", on_change=self.do_out_format)

        self.form.add_file_picker(
            name="outfile_path", label="output file location", mode="directory",
            default = ".", on_change=self.do_outfile_path)
        self.form.add_text("outfile_name", "Output File Name", 
        default=f"MyFileToolReport", on_change=self.do_outfile_name)
        # Ctrl+Shift+M opens the magnifier from anywhere in the app (bind_all = any frame/form);
        # both cases because Shift gives "M" and Caps Lock flips it to "m"
        self._mag = None
        self.app.root.bind_all("<Control-Shift-M>", self.on_mag)
        self.app.root.bind_all("<Control-Shift-m>", self.on_mag)
        self.form.add_button("Execute", callback=self.on_run, variant="primary")

        # background search: the worker puts its result here, check_results picks it up
        self._searching = False
        self._results = queue.Queue()

        # 2. Declare your outputs
        self.console = self.add_console("File Search Results", parent=self)
        self.console.configure( borderwidth=10, relief="groove")
        self.console.grid(row=0, column=1, sticky="nsew")

        # 3. Setup Top Menu Bar
        self.setup_menu()

    def setup_menu(self):
        # Top-level Menu: Configuration
        config_menu = self.menu("Configuration")
#        config_menu.add_item(
#            "On/Off Options)",
#            self.open_onoff_options,
#            shortcut="Ctrl+P",
#        )
        config_menu.add_item(
            "On or Off Toggles",
            self.open_floating_window_onoffs,
            shortcut="Ctrl+P",
        )
       
 #       config_menu.add_item(
 #           "Operations with choices",
 #           self.open_floating_window_choices,
 #           shortcut="Ctrl+Shift+P",
 #       )

        config_menu.add_item(
            "Help",
            self.show_help,
            shortcut="Ctrl+Shift+H",
        )
        config_menu.add_item(
            "Find Duplicate Files",
            self.open_duplicates_window,
            shortcut="Ctrl+D",
        )
        config_menu.add_separator()
        config_menu.add_item("Exit", self.app.root.quit, shortcut="Alt+F4")

    # =========================================================================
    # OPTION 1: MODAL POPUP DIALOG (self.prompt_form)
    # Recommended for straightforward configuration steps
    # =========================================================================

    # =========================================================================
    # DUPLICATE FINDER: same contents (names ignored), choose what to delete
    # =========================================================================

    def open_duplicates_window(self):
        if getattr(self, "dup_window", None) is not None and self.dup_window.winfo_exists():
            self.dup_window.lift()
            return
        win = self.dup_window = tk.Toplevel(self)
        win.title("Duplicate Files")
        win.geometry("980x560")
#        win.configure(bg=self.theme.get("bg", "#181825"))
        win.configure(bg="navajo white", borderwidth=10, relief="groove")
        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)

        self._dup_marked = set()      # tree item ids ticked for deletion
        self._dup_queue = queue.Queue()
        self._dup_scanning = False

        top = ttk.Frame(win, padding=6)
        top.configure( borderwidth=10, relief="groove")
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._dup_status = ttk.Label(top, text="Press Scan to search the Search Location (uses the current filters).")
        self._dup_status.pack(side="left")
        ttk.Button(top, text="Scan", command=self.dup_scan).pack(side="right")
        ttk.Button(top, text="Stop", command=self.dup_stop).pack(side="right", padx=4)
        folder = ttk.Frame(win, padding=(6, 0, 6, 6))
        folder.configure( borderwidth=10, relief="groove")
        folder.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Label(folder, text="Folder or drive to scan:").pack(side="left")
        start = str(self.form.get_value("directory") or self.p.directory or ".")
        self._dup_dir = tk.StringVar(value=start)
        ttk.Entry(folder, textvariable=self._dup_dir).pack(side="left", fill="x", expand=True, padx=6)

        def _browse():
            from tkinter import filedialog
            chosen = filedialog.askdirectory(parent=win, initialdir=self._dup_dir.get() or None,
                                             title="Folder or drive to scan", mustexist=True)
            if chosen:
                self._dup_dir.set(os.path.normpath(chosen))
        ttk.Button(folder, text="Browse...", command=_browse).pack(side="left")

        cols = ("del", "size", "modified", "path")
        tree = self._dup_tree = ttk.Treeview(win, columns=cols, show="tree headings", selectmode="browse")
        tree.heading("#0", text="Set")
        tree.heading("del", text="Delete?")
        tree.heading("size", text="Size")
        tree.heading("modified", text="Modified")
        tree.heading("path", text="Path")
        tree.column("#0", width=110, stretch=False)
        tree.column("del", width=60, anchor="center", stretch=False)
        tree.column("size", width=90, anchor="e", stretch=False)
        tree.column("modified", width=140, stretch=False)
        tree.column("path", width=560)
        tree.grid(row=1, column=0, sticky="nsew", padx=6)
        sb = ttk.Scrollbar(win, orient="vertical", command=tree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)
        tree.bind("<Button-1>", self.dup_click)

        bar = ttk.Frame(win, padding=6)
        bar.configure( borderwidth=10, relief="groove")
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        for label, how in (("Keep newest", "newest"), ("Keep oldest", "oldest"),
                           ("Keep shortest path", "shortest"), ("Keep first listed", "first")):
            ttk.Button(bar, text=label, command=lambda h=how: self.dup_mark_all(h)).pack(side="left", padx=2)
        ttk.Button(bar, text="Keep all", command=self.dup_clear_marks).pack(side="left", padx=2)
        ttk.Button(bar, text="Delete marked (Recycle Bin)", command=self.dup_delete).pack(side="right", padx=2)

        def _close():
            win.destroy()
            self.dup_window = None
        win.protocol("WM_DELETE_WINDOW", _close)

    def dup_scan(self):
        if self._dup_scanning:
            return
        target = self._dup_dir.get().strip()
        if not os.path.isdir(target):
            self._dup_status.configure(text=f"Not a folder or drive: {target}")
            return
        self._dup_scanning = True
        self._dup_stop = threading.Event()
        stop = self._dup_stop
        self._dup_status.configure(text="Scanning...")
        self._dup_tree.delete(*self._dup_tree.get_children())
        self._dup_marked.clear()

        def worker():
            try:
                sets = self.p.find_duplicates(target,
                                              progress=lambda m: self._dup_queue.put(("progress", m)),
                                              stop=stop)
                self._dup_queue.put(("done", (sets, stop.is_set())))
            except (Exception, SystemExit) as e:
                self._dup_queue.put(("error", str(e)))
        threading.Thread(target=worker, daemon=True).start()
        self.after(100, self.dup_poll)

    def dup_stop(self):
        if self._dup_scanning:
            self._dup_stop.set()
            self._dup_status.configure(text="Stopping...")

    def dup_poll(self):
        if getattr(self, "dup_window", None) is None or not self.dup_window.winfo_exists():
            self._dup_scanning = False
            return
        try:
            while True:
                kind, data = self._dup_queue.get_nowait()
                if kind == "progress":
                    self._dup_status.configure(text=data[-90:])
                elif kind == "error":
                    self._dup_status.configure(text=f"Error: {data}")
                    self._dup_scanning = False
                    return
                else:
                    sets, stopped = data
                    self.dup_fill(sets)
                    if stopped:
                        self._dup_status.configure(
                            text="Stopped early. " + self._dup_status.cget("text"))
                    self._dup_scanning = False
                    return
        except queue.Empty:
            pass
        self.after(100, self.dup_poll)

    def dup_fill(self, sets):
        tree = self._dup_tree
        wasted = 0
        for n, group in enumerate(sets, 1):
            size = group[0][1]
            wasted += size * (len(group) - 1)
            parent = tree.insert("", "end", text=f"Set {n}", open=True,
                                 values=("", bytes_to_str(size), "", f"{len(group)} identical files"))
            for path, sz, mod in group:
                tree.insert(parent, "end", values=("[ ]", bytes_to_str(sz),
                            mod.strftime("%Y-%m-%d %H:%M"), path))
        self._dup_status.configure(
            text=f"{len(sets)} duplicate set(s); {bytes_to_str(wasted)} could be reclaimed."
            if sets else "No duplicate files found.")

    def dup_files(self):
        """Yield (set row, [file rows]) for every set."""
        for parent in self._dup_tree.get_children():
            yield parent, list(self._dup_tree.get_children(parent))

    def dup_set_mark(self, item, on):
        if on:
            self._dup_marked.add(item)
        else:
            self._dup_marked.discard(item)
        self._dup_tree.set(item, "del", "[X]" if on else "[ ]")

    def dup_click(self, event):
        tree = self._dup_tree
        if tree.identify_region(event.x, event.y) != "cell" or tree.identify_column(event.x) != "#1":
            return
        item = tree.identify_row(event.y)
        if item and tree.parent(item):          # only file rows have a checkbox
            self.dup_set_mark(item, item not in self._dup_marked)
            return "break"

    def dup_clear_marks(self):
        for item in list(self._dup_marked):
            self.dup_set_mark(item, False)

    def dup_mark_all(self, keep):
        """Mark everything for deletion except the one file kept in each set."""
        tree = self._dup_tree
        for _, rows in self.dup_files():
            def path(r): return tree.set(r, "path")
            def mod(r): return tree.set(r, "modified")
            if keep == "newest":
                survivor = max(rows, key=lambda r: (mod(r), -len(path(r))))
            elif keep == "oldest":
                survivor = min(rows, key=lambda r: (mod(r), len(path(r))))
            elif keep == "shortest":
                survivor = min(rows, key=lambda r: (len(path(r)), path(r)))
            else:
                survivor = rows[0]
            for r in rows:
                self.dup_set_mark(r, r != survivor)

    def dup_delete(self):
        from tkinter import messagebox
        tree = self._dup_tree
        todo = []
        for _, rows in self.dup_files():
            marked = [r for r in rows if r in self._dup_marked]
            if len(marked) == len(rows):
                messagebox.showwarning("Duplicate Files",
                    "Every copy in one set is ticked. Untick at least one copy to keep, "
                    "then try again. Nothing was deleted.", parent=self.dup_window)
                return
            todo.extend(marked)
        if not todo:
            messagebox.showinfo("Duplicate Files", "Nothing is ticked.", parent=self.dup_window)
            return
        if not messagebox.askyesno("Delete duplicates",
                f"Move {len(todo)} file(s) to the Recycle Bin?", parent=self.dup_window):
            return
        try:
            from send2trash import send2trash
        except ImportError:
            messagebox.showerror("Duplicate Files", "The send2trash package is needed (pip install send2trash).",
                                 parent=self.dup_window)
            return
        done = failed = 0
        for item in todo:
            try:
                send2trash(os.path.normpath(tree.set(item, "path")))
                self._dup_marked.discard(item)
                tree.delete(item)
                done += 1
            except Exception:
                failed += 1
        # drop sets that no longer have duplicates
        for parent, rows in list(self.dup_files()):
            if len(rows) < 2:
                tree.delete(parent)
        self._dup_status.configure(text=f"Moved {done} file(s) to the Recycle Bin"
                                        + (f"; {failed} failed." if failed else "."))

    def on_mag(self, event=None):
        # already open? close it (the key toggles) instead of stacking copies
        if self._mag is not None and self._mag.master.winfo_exists():
            self._mag.master.destroy()
            self._mag = None
            return "break"
        self._mag = run_magnifyer(self.app.root)
        return "break"

    def show_help(self):
        epilog ="""\
                                                                    Usage: TkFileTool.py [OPTIONS] [pattern] [path]
        
     Arguments:
        [pattern]  exact file name or glob (* ? [abc]); optional with --grep, -E or -t
        [path]...  the root directories for the filesystem search (optional)
        
    Options:epil
        TkFileTool.py [opt. switches] <file name> [path] current directory used if not given
        TkFileTool.py -n <file to search for>
        TkFileTool.py "view*.py" (wildcards * ? [abc] for partial names - quote them on Mac/Linux)
        TkFileTool.py -o <output file name> (stdout default)
        TkFileTool.py -c (cat file contents if found)
        TkFileTool.py -E <extension> (filter results by file extension)
        TkFileTool.py --grep "keyword" -E txt,py [folder] (text-only content search)
        TkFileTool.py --grep "error*timeout?" --grep-glob -i "*.log" [folder]
            Grep prints path:line:text. -i applies to file names and contents.
            Glob matches within one line. Blank GUI Grep text disables grep.
            UTF-8 and BOM-marked UTF-16/32 supported; binary/undecodable files skipped.
            Tree, cat and command modes operate on the grep-matching files.
        TkFileTool.py -f <output file format>  (txt, csv, json, jsonl, yaml, yml)
        TkFileTool.py -d (return a dir of specified directory)
        TkFileTool.py -v (verbose output <file name , size, date>)
        TkFileTool.py -i (ignore case on matches)
        TkFileTool.py -sm (sort results by file modification time) **use -s forward/reverse for direction**
        TkFileTool.py -sz (sort results by file size) **use -s forward/reverse for direction**
        TkFileTool.py -p (find partial matches (like *filename*))
        TkFileTool.py -l (print file statistics <line count, word count, char count>)
        TkFileTool.py -H Search hidden files and directories
        TkFileTool.py -s <forward/reverse> List of files sorted forward or reverse
        TkFileTool.py -m <depth> Set maximum search depth (0 or not given = unlimited, 1 = starting folder only)
        TkFileTool.py -e Exclude entries that match the given glob pattern
        TkFileTool.py -S Limit results based on the size of files using the format <+-><NUM><UNIT>. 
                  '+': file size must be greater than or equal to this
                  '-': file size must be less than or equal to this
        
                If neither '+' nor '-' is specified, file size must be exactly equal to this.
                Use one + and one - together for a range: -S +10KB -S -20KB
                'NUM':  The numeric size (e.g. 500)
                'UNIT': The units for NUM. They are not case-sensitive.
                Allowed unit values:
                'Bs':   bytes
                'KB':   kilobytes (base ten, 10^3 = 1000 bytes)
                'MB':   megabytes
                'GB':   gigabytes
                'TB':   terabytes
                'PB':   petabytes   
                'KiB':  kilobytes (1024 bytes)
                'MiB':  megabytes
                'GiB':  gigabytes
                'TiB':  terabytes
                'PiB':  petabytes    
                ** 2 -S arguments, one specifying a +<val> and the other a -<val> are allowed
                ** However specifying 2, -S + or 2 -S - raise an ambiguous error  
                ** specifying both is saying - if size > this AND < that, show it
        TkFileTool.py -x Execute a command for each search result
        TkFileTool.py -X Execute a command with all search results at once
        TkFileTool.py -T Display search results in a visual tree hierarchy
        TkFileTool.py -t Filter by type: file (f), directory (d/dir), symlink (l),
                               executable (x), empty (e), socket (s), pipe (p), char-device
                               (c), block-device (b`
    TkFileTool.py -h (display this help message)
 """
        self.console.write_line(epilog)


    def open_floating_window_onoffs(self):
        if self.onoffs_window:
            return
        self.onoffs_window = True
        popup = tk.Toplevel(self)
        popup.title("On/Off Options")
        popup.geometry("1010x730")
        popup.configure(bg=self.theme.get("bg", "#181825"))
        popup.configure(bg="navajo white", borderwidth=10, relief="groove")

        container = ttk.Frame(popup, style="Surface.TFrame", padding=14)
        container.grid(row=0, column=0, sticky="ew")
        container.rowconfigure(0, weight=0)
        container.rowconfigure(1, weight=1)
        container.rowconfigure(2, weight=1)
        container.columnconfigure(0, weight=0)
        container.columnconfigure(1, weight=1)
        container.columnconfigure(2, weight=1)
        container.columnconfigure(3, weight=1)
    

        # One bordered "File Operations" frame spanning columns 0-1; the two
        # partitions inside it (leftside2 / rightside2) are untitled and borderless.
        fileops = self.add_form("File Operations", parent=container)
        fileops.restyle(borderwidth=10, relief="groove")
        fileops.grid(
            row=0,
            column=0,
            columnspan=2,
            rowspan=2,
            sticky="nws",
            padx=0,
            pady=10,
        )
        halves = fileops.add_row_container(2)

        leftside2 = self.add_form("", parent=halves)
        leftside2.grid(row=0, column=0, sticky="nw")

        # Dropdown boxes
        leftside2.add_checkbox(
                "hidden", "Show Hidden Files", default=self.p.hidden, on_change=self.do_hidden
 
        )
        leftside2.add_checkbox(
                "igcase", "Ignore Case", default=self.p.ignorecase, on_change=self.do_igcase
            )
        leftside2.add_checkbox(
                "partial", "Partial Matches", default=self.p.partial, on_change=self.do_partial
            )

        leftside2.add_dropdown("type", "Filter by File Type", self.FILE_TYPES,
                 on_change=self.do_type
            )   
        # Dropdown boxes RON HERE
 

        rightside2 = self.rightside2 = self.add_form("", parent=halves)
        rightside2.grid(row=0, column=1, sticky="nw")

        rightside2.add_text("extension", "Comma list of extensions", 
            default=f"", on_change=self.do_extention)
        rightside2.add_text("exclude", "Exclude patterns (comma list, -e)",
            default=f"", on_change=self.do_exclude)
        self.SIZE_UNIT_CHOICES = ["B", "KB", "MB", "GB", "TB", "PB", "KiB", "MiB", "GiB", "TiB", "PiB"]
        for key, label in (("size_min", "At least (min size)"), ("size_max", "At most (max size)")):
            row = rightside2.add_row_container(2)
            row.columnconfigure(0, weight=3)
            row.columnconfigure(1, weight=1)
            num = rightside2.add_text(key, label, default="", parent=row,
                                      on_change=self.do_size)
            num.master.grid(row=0, column=0, sticky="ew", padx=(0, 6))
            unit = rightside2.add_dropdown(key + "_unit", "Unit", self.SIZE_UNIT_CHOICES,
                                           default="MB", parent=row, on_change=self.do_size)
            unit.master.grid(row=0, column=1, sticky="ew")
        rightside2.add_text("execute","Run command on EACH file (-x) use {} for the file",
            default=f"", on_change=self.do_execute)
        rightside2.add_text("exec_batch","Run command ONCE on ALL files (-X)",
            default=f"", on_change=self.do_exec_batch)
        rightside2.add_number(
            "maxdepth",
            "Max depth",
            default=self.p.maxdepth,
            min_val=0,
            max_val=500,
           step=1,
            on_change=self.do_maxdepth,
        )    
 
        botside2 = self.add_form("", parent=container)
 #       botside2.restyle( borderwidth=10, relief="groove")
        botside2.grid(
            row=2,
            column=0,
            columnspan=2,
            sticky="nws",
            padx=0,
            pady=10,
        )         

        leftside = self.add_form("On/Off Toggles", parent=container)
        leftside.restyle( borderwidth=10, relief="groove")
        leftside.grid(
             row=0,
             column=2,
             rowspan=2,
             sticky="nws",
             padx=0,
             pady=10,
         )       

 
        leftside.add_checkbox(
            "treeview", "Show Tree View of the results", default=self.p.tree, on_change=self.do_treeview
        )
        leftside.add_checkbox(
            "ascii", "Plain ASCII tree (|-- instead of ├──)", default=self.p.use_ascii, on_change=self.do_ascii
        )
        leftside.add_checkbox(
             "do_long", "Long output", default=self.p.do_long, on_change=self.do_do_long
         )

        leftside.add_checkbox(
            "verbose", "Verbose mode", default=self.p.verbose, on_change=self.do_verbose
        )

        leftside.add_checkbox(
            "catfiles", "Run cat <file>", default=self.p.docat, on_change=self.do_runcat
        )

        rightside = self.add_form("On/Off Choices", parent=container)
        rightside.restyle( borderwidth=10, relief="groove")
        rightside.grid(
               row=0,
               column=3,
               rowspan=2,
               sticky="nws",
               padx=0,
               pady=10,
           )                



 

        # Option checkbox
 #       rightside.add_checkbox(
 #           "auto_clean", "Auto-clean null rows on ingest", default=True
 #       )
        topics = ["Dont Sort", "Sort Alphabetically","Sort by Filesize", "Sort by File Modification"]
        rightside.add_radio(
            "sorts",
            "Select Sort Method",
            topics,
            default=topics[0],
            horizontal=False,
            on_change=self.on_topic_selected,
        )

        botside = self.add_form("File Operations", parent=container)
 #       botside.restyle( borderwidth=10, relief="groove")
        botside.grid(
               row=2,
               column=2,
               columnspan=2,
               sticky="nws",
               padx=0,
               pady=10,
           )         

           # Action Buttons inside the popup
        def _on_submit():
            popup.destroy()
            self.onoffs_window = False
 
        botside.add_button(
            "Close Window", callback=_on_submit, variant="primary"
        )
        # Intercept the close button event
        popup.protocol("WM_DELETE_WINDOW", _on_submit)


    def on_topic_selected(self, topic_name: str):
   
        if topic_name == "Sort by Filesize":
            self.p.sortsize = True
            self.p.sortmod = False
            self.p.sortalpha = False
            self.p.sorted = "size"
        elif topic_name == "Sort by File Modification":
            self.p.sortmod = True
            self.p.sortsize = False
            self.p.sortalpha = False
            self.p.sorted = "mod"
        elif topic_name == "Sort Alphabetically":
            self.p.sortalpha = True
            self.p.sortsize = False
            self.p.sortmod = False
            self.p.sorted = "alpha"
        else:
            self.p.sortalpha = False
            self.p.sortsize = False
            self.p.sortmod = False
            self.p.sorted = "None"
  
   




 
    def open_floating_window_choices(self):
        if self.choices_window:
            return
        self.choices_window = True
        popup2 = tk.Toplevel(self)
        popup2.title("Options W. Choices")
        popup2.geometry("480x440")
        popup2.configure(bg=self.theme.get("bg", "#181825"))
 
        container2 = ttk.Frame(popup2, style="Surface.TFrame", padding=14)
        container2.grid(row=0, column=0, sticky="ew")
        container2.rowconfigure(0, weight=0)
        container2.rowconfigure(1, weight=1)
        container2.rowconfigure(2, weight=1)
        container2.columnconfigure(0, weight=0)
        container2.columnconfigure(1, weight=1)
        container2.columnconfigure(2, weight=1)
 
          # Action Buttons inside the popup
        botside2 = self.add_form("", parent=container2)

        def _on_submit():
            vals = botside2.get_values()
            self.on_apply_inputs(vals)
            popup2.destroy()
            self.choices_window = False
        botside2.add_button(
            "Close Window", callback=_on_submit, variant="primary"
        )
        popup2.protocol("WM_DELETE_WINDOW", _on_submit)

    def do_type(self, inputs):
        # same translation the command line does: name -> canonical type, and
        # tell the search to look at directories too (they only show up in os.walk's dirs)
        self.p.type = self.p.TYPE_ALIASES.get(str(inputs).strip().lower())    # "any" -> None
        self.p.type_wants_dirs = self.p.type in ("dir", "symlink", "empty")


    def do_runcat(self, inputs):
        self.p.docat = inputs

    def do_hidden(self, inputs):
        self.p.hidden = inputs
   
    def on_apply_inputs(self, values: dict):
#        self.console.write_heading("RECEIVED CONFIGURATION FROM POPUP WINDOW")
#        for k, v in values.items():
#            self.console.write_line(f"  • {k}: {v}", "info")

#        feed = values.get("data_source") or values.get("strategy") or "Custom"
#        infile = (
#            values.get("dataset_file") or values.get("model_weights") or "Not Specified"
#        )
#        filename = os.path.basename(infile) if infile else "None"

        pass      
      

    def do_maxdepth(self, inputs):
        # chkstr_isnum returns the types int/float, never the strings "int"/"float",
        # so the old test never matched and the box never changed anything
        try:
            self.p.maxdepth = int(float(inputs))
        except (TypeError, ValueError):
            pass            # box is empty or mid-typing: keep the last good depth

    def do_showdir(self, inputs=None):
        if isinstance(inputs, dict) and "directory" in inputs:
            self.p.directory = inputs["directory"]
        self.p.dodir = True
        try:
            result = self.p.run_search(is_gui=True)
            if result is not None:
                for c in result.split("\n"):
                    self.console.write_line(c)
        finally:
            self.p.dodir = None

    def do_do_long(self,inputs):
        self.p.do_long = inputs

    def do_treeview(self, inputs):
        self.p.tree = inputs

    def do_ascii(self, inputs):
        self.p.use_ascii = inputs

    def do_execute(self, inputs):
        # empty box = off
        self.p.execute = inputs.strip() or None
        self.p.doexec = bool(self.p.execute)

    def do_exec_batch(self, inputs):
        self.p.exec_batch = inputs.strip() or None
        self.p.doexec_batch = bool(self.p.exec_batch)

    def do_partial(self, inputs):
        self.p.partial = inputs

    def do_verbose(self, inputs):
        self.p.verbose = inputs

    def do_igcase(self, inputs):
         self.p.ignorecase = inputs

    def do_out_format(self, inputs):
 #       breakpoint()
        self.p.format = None if inputs in (None, "", "None") else inputs
        stripped = self.p.output_file_name.split(".")
        if self.p.format:
            self.p.output_file_name = stripped[0] + "." + self.p.format
        else:
            self.p.output_file_name = stripped[0]
        self.p.output_file = self.p.output_file_path  + "/" + self.p.output_file_name
        self.form.set_value("outfile_name", self.p.output_file_name)
        if self.DEBUG:
            sys.stderr.write(f'Format Update - output_file = {self.p.output_file}\n')
            sys.stderr.flush()

    def do_outfile_path(self, inputs):
        self.p.output_file_path = inputs
        if self.p.output_file_name:
            self.p.output_file = inputs + "/" + self.p.output_file_name
            if self.DEBUG:
                sys.stderr.write(f'output_file_path updated to:({inputs}) {self.p.output_file_path}\n')
                sys.stderr.flush()
        if self.DEBUG:     
            sys.stderr.write(f'Path update - output_file = {self.p.output_file}\n')
            sys.stderr.flush()

    def do_outfile_name(self, inputs):
 #       breakpoint()
        self.p.output_file_name = inputs
        if self.p.output_file_path:
            if self.p.format:
                stripped = inputs.split(".")
                if len(stripped) >= 1:
                    inputs = stripped[0]
                inputs = inputs + "." + self.p.format
            self.p.output_file = self.p.output_file_path + "/" + inputs 
            if self.DEBUG:
                sys.stderr.write(f'output_file_name updated to:({inputs}) {self.p.output_file_name}\n')
                sys.stderr.flush()

        else:
            self.p.output_file = inputs
        if self.DEBUG:
            sys.stderr.write(f'Filename Update - output_file = {self.p.output_file}\n')
            sys.stderr.flush()

    def do_filename(self, inputs):
        self.p.filename = inputs

    def do_grep(self, inputs):
        self.p.grep = inputs if inputs != "" else None

    def do_grep_glob(self, inputs):
        self.p.grep_glob = bool(inputs)

    def do_directory(self, inputs):
        self.p.directory = inputs

    def do_sort_dir(self, inputs):
        self.p.sortdir = inputs

    def do_size(self, inputs=None):
        """Size filter from the GUI: a number box plus a unit dropdown for min and for max."""
        form = self.rightside2
        self.p.size_lower = None      # file must be >= this
        self.p.size_upper = None      # file must be <= this
        self.p.size_exact = None      # file must be == this
        for key, attr in (("size_min", "size_lower"), ("size_max", "size_upper")):
            number = str(form.get_value(key) or "").strip()
            unit = str(form.get_value(key + "_unit") or "B").strip()
            if not number:
                continue
            nbytes = str_to_bytes(number + unit)
            if nbytes is None:
                continue              # half-typed value, wait for the next keystroke
            setattr(self.p, attr, nbytes)
        if (self.p.size_lower is not None and self.p.size_upper is not None
                and self.p.size_lower > self.p.size_upper):
            self.p.size_lower = self.p.size_upper = None    # impossible range, ignore it
        # True when any size filter is active (shows the Size column)
        self.p.size = any(v is not None for v in
                          (self.p.size_lower, self.p.size_upper, self.p.size_exact))

    def do_exclude(self, inputs):
        """Comma list of .gitignore-style patterns to leave out, e.g. "node_modules/, *.log"."""
        self.p.exclude_rules = [(pat.strip(), False) for pat in inputs.split(",") if pat.strip()]
        self.p.exclude = [r[0] for r in self.p.exclude_rules] or None

    def do_extention(self, inputs):
        self.p.extension_rules = []
        if inputs.strip().lstrip("."):
            for e in inputs.split(","):
                cleaned = e.strip().lstrip(".").lower()
                if cleaned:
                    self.p.extension_rules.append(cleaned)
        """     
        self.p.extension_rules = [e.strip().lstrip(".").lower()
                                for arg in (inputs or []) for e in inputs.split(",")
                                if e.strip().lstrip(".")]
        """
        if self.p.extension_rules != []:
            self.p.filterby_ext = True
        else:
            self.p.extension_rules = None
            self.p.filterby_ext = False


    def on_run(self, inputs: dict):
        # 3. Drop in your backend logic!
        # inputs is automatically a clean dict: {'username': '...', 'mode': '...', 'file_path': '...'}

        if self._searching:
            self.console.write_line("A search is already running...")
            return
        self._searching = True
        self.console.write_line("Searching...")
        # the search runs on its own thread so the window stays alive
        # Freeze all filters on the GUI thread; later edits apply to the next run.
        search_options = copy.copy(self.p)
        threading.Thread(target=self.search_worker, args=(search_options,), daemon=True).start()
        self.after(100, self.check_results)

    def search_worker(self, search_options):
        # background thread: never touch widgets here, just hand the text back
        try:
            result = search_options.run_search(is_gui=True)
        except (Exception, SystemExit) as e:
            result = f"Error: {e}"
        self._results.put((result, search_options))

    def print_chunk(self):
        # GUI thread: print 500 lines at a time so the window keeps moving
        chunk = self._lines[:500]
        self._lines = self._lines[500:]
        self.console.write_line("\n".join(chunk))
        if self._lines:
            self.after(10, self.print_chunk)

    def check_results(self):
        # GUI thread: look for a finished search every 100 ms
        try:
            result, search_options = self._results.get_nowait()
        except queue.Empty:
            self.after(100, self.check_results)
            return
        self._searching = False
        self.p.found_files = search_options.found_files
        self.p.grep_matches = search_options.grep_matches
        if result != None:
            self._lines = result.split("\n")
            self.print_chunk()
        """
        self.console.write_heading("Argument List")
        for name, value in self.apself.p.cdict.items():
            self.console.write_line(f"Var {name}: {value}")
        self.apself.p.cdict["_run_gui"] = False
        self.console.write_line(f"_run_gui: {self.apself.p.cdict['\"_run_gui\"']}")
        self.apself.p.cdict["_run_gui"] = True
        self.console.write_line(f"_run_gui: {self.apself.p.cdict['\"_run_gui\"']}")
   """



def safe_print_stdout(content):
    try:
        sys.stdout.write(content)
        sys.stdout.flush()
    except (UnicodeEncodeError, OSError):
        sys.stdout.buffer.write(content.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()

def safe_print_stderr(content):
    try:
        sys.stderr.write(content)
        sys.stderr.flush()
    except (UnicodeEncodeError, OSError):
        sys.stderr.buffer.write(content.encode("utf-8", errors="replace"))
        sys.stderr.buffer.flush()

"""
To Code Yet

"""

_NON_TEXT_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f]")
_BINARY_EXTENSIONS = frozenset({
    ".exe", ".dll", ".so", ".pyc", ".bin", ".pdf", ".zip", ".gz", ".7z",
    ".rar", ".tar", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico",
    ".webp", ".mp3", ".mp4", ".wav", ".avi", ".ogg", ".woff", ".ttf",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".db", ".sqlite",
})


def grep_text_file(path, pattern, use_glob=False, ignorecase=False):
    """Return (line number, text) matches only after validating the entire file.

    Search UTF-8 and BOM-marked UTF-16/32. Reject known binary containers,
    invalid encodings and embedded non-text controls, even after an early hit.
    Glob mode searches within each line; literal mode treats wildcards literally.
    Memory use is proportional to matching output plus the longest input line.
    """
    if os.path.splitext(path)[1].lower() in _BINARY_EXTENSIONS:
        return []
    needle = pattern.casefold() if ignorecase else pattern
    matcher = re.compile(fnmatch.translate(f"*{needle}*")) if use_glob else None
    matches = []
    try:
        with open(path, "rb") as raw:
            if not stat.S_ISREG(os.fstat(raw.fileno()).st_mode):
                return []
            prefix = raw.read(4096)
            if prefix.startswith((b"%PDF-", b"PK\x03\x04", b"MZ", b"\x89PNG",
                                  b"GIF87a", b"GIF89a", b"\xff\xd8\xff", b"\x1f\x8b")):
                return []
            if prefix.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
                encoding = "utf-32"
            elif prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
                encoding = "utf-16"
            else:
                encoding = "utf-8-sig"
            raw.seek(0)
            with io.TextIOWrapper(raw, encoding=encoding, errors="strict") as stream:
                for number, line in enumerate(stream, 1):
                    if _NON_TEXT_CHARACTERS.search(line):
                        return []
                    text = line.rstrip("\r\n")
                    candidate = text.casefold() if ignorecase else text
                    matched = (matcher.match(candidate) is not None
                               if matcher is not None else needle in candidate)
                    if matched:
                        matches.append((number, text))
    except UnicodeError:
        return []  # Undecodable content is not eligible for this text-only search.
    except OSError as exc:
#        safe_print_stderr(f"Error reading text file {path}: {exc}\n")
        return []
    return matches


def is_binary_file(filepath):
    """Check if a file appears to contain binary data."""
    try:
        if os.path.isdir(filepath):
            return False
        with open(filepath, "rb") as f:
            chunk = f.read(1024)
            return b"\x00" in chunk
    except OSError:
        return False

def run_for_file(args):
    """Run command template for an individual file result."""
    template, name = args
    if "{}" in template:
        cmd = template.replace("{}", f'"{name}"')
    else:
        cmd = f'{template} "{name}"'
    is_bin = is_binary_file(name)
    try:
        p = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL
        )
        return name, p.returncode, p.stdout or "", p.stderr or "", is_bin
    except Exception as e:
        return name, -1, "", str(e), is_bin

def exec_on_files(template, files, workers=8, output_file="stdout"):
    """Run a command template on each matching file in parallel."""
    file_paths = [f[0] if isinstance(f, (tuple, list)) else f for f in files]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_for_file, [(template, f) for f in file_paths]))

    output_lines = []
    had_binary = False
    had_error = False
    for name, rc, out, err, is_bin in results:
        header = f"== {name} (rc={rc})"
        output_lines.append(header)
        if out:
            output_lines.append(out.rstrip("\r\n"))
        if err:
            safe_print_stderr(err if err.endswith("\n") else err + "\n")
        if is_bin:
            had_binary = True
        if rc != 0:
            had_error = True

    content = "\n".join(output_lines) + "\n" if output_lines else ""
    if output_file == "stdout":
        safe_print_stdout(content)
    else:
        try:
            with open(output_file, "w", encoding="utf-8", errors="replace") as f:
                f.write(content)
        except OSError as e:
            safe_print_stderr(f"Error writing to {output_file}: {e}\n")

    if had_binary and had_error:
        safe_print_stderr("[TkFileTool] Note: one or more matching files appeared to be binary. Tip: use '-E <ext>' or '-t f' to narrow search to text files.\n")
    elif had_error:
        safe_print_stderr("[TkFileTool] Note: command returned non-zero exit code for some files. Tip: verify command syntax or file types.\n")

def exec_batch_on_files(template, files, output_file="stdout"):
    """Run a command once passing all matching files as arguments and via stdin."""
    file_paths = [f[0] if isinstance(f, (tuple, list)) else f for f in files]
    if not file_paths:
        return

    quoted_files = " ".join(f'"{f}"' for f in file_paths)
    if "{}" in template:
        cmd = template.replace("{}", quoted_files)
    else:
        cmd = f"{template} {quoted_files}"

    had_binary = any(is_binary_file(f) for f in file_paths)
    try:
        p = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            input="\n".join(file_paths) + "\n",
        )
        if output_file == "stdout":
            if p.stdout:
                safe_print_stdout(p.stdout)
        else:
            with open(output_file, "w", encoding="utf-8", errors="replace") as f:
                if p.stdout:
                    f.write(p.stdout)

        if p.stderr:
            safe_print_stderr(p.stderr)

        if p.returncode != 0:
            safe_print_stderr(f"[TkFileTool] Note: batch command exited with code {p.returncode}. (Tip: verify command syntax or file types)\n")
            if had_binary:
                safe_print_stderr("[TkFileTool] Note: batch list included binary files. Tip: use '-E <ext>' or '-t f' to search only text files.\n")
    except Exception as e:
        safe_print_stderr(f"[TkFileTool] Error executing batch command: {e}\n")

class Manipulate_files:
    """Provide the main engine behind an all-around file finding tool.

    Attributes:
        format_list (list[str]): Allowed output file formats.
        output_file (str | None): Output path, or "stdout" for the console.
        directory (str | None): Root directory of the search.
        filename (str | None): Name or glob pattern to search for.
        gitignore_rules (list[tuple[str, bool]]): Loaded ``.gitignore``
            rules as (pattern, negated) pairs.
    """
    # maps every accepted -t spelling to its canonical type name
    TYPE_ALIASES = {
        "f": "file", "file": "file",
        "d": "dir", "dir": "dir", "directory": "dir",
        "l": "symlink", "link": "symlink", "symlink": "symlink",
        "x": "executable", "exec": "executable", "executable": "executable",
        "e": "empty", "empty": "empty",
        "s": "socket", "socket": "socket",
        "p": "pipe", "pipe": "pipe", "fifo": "pipe",
        "c": "char", "char": "char", "char-device": "char",
        "b": "block", "block": "block", "block-device": "block",
    }


    @Timed
    def __init__(self):
        """Parse command-line arguments, run the search, and print results.

        Raises:
            SystemExit: If no file name is specified or the specified
                directory does not exist.
        """
        self.format_list = [ # list of allowed output file formats
            "txt", "csv", "json", "jsonl", "yaml", "yml"
        ]
        self.output_file = None
        self.docat = None
        self.dodir = None
        self.verbose = None
        self.format = None
        self.directory = None
        self.filename = None
        self.gitignore_file = None
        self.gitignore_base = None
        self.file_sz = 0
        self.file_sz_str = ""
        self.file_hid = 0
        self.gitignore_rules = []
        self.execute = None
        self.exec_batch = None
        self.doexec = False
        self.doexec_batch = False
        self.tree = False
        self.use_ascii = False
        self.found_files = []
        self.sortdir = "None"
        # Majoy bypas decision if -gui given hand off to GUI
        self.parse_arguments()
        if  self.run_gui:
            app = QuickApp(title="TkFileTools", size=(900, 850), use_ctk=True, resizable=True,theme="Dark Obsidian", caller=self)
            app.set_single_tool(MyFileUtilityTool)
            app.run()
        # Else process the user give inputs from cmd and output 
        else:
            self.run_search(is_gui=False)
 
    def run_exec(self, found_files, out_to):
        if self.doexec:
            exec_on_files(self.execute, found_files, output_file=out_to)
        else:
            exec_batch_on_files(self.exec_batch, found_files, output_file=out_to)

    def run_search(self, is_gui):
        if not self.dodir and not self.filename and (self.type or self.grep is not None):
            self.filename = "*"      # a type filter alone (e.g. dirs only) needs no name
        if not self.dodir and not self.filename:
            if is_gui:
                return "Error: Please specify a search pattern (e.g. -n <name> or positional pattern)."
            else:
                sys.stderr.write("Error: Please specify a search pattern (e.g. -n <name> or positional pattern).\n")
                sys.stderr.flush()
                sys.exit(1)
        if self.dodir and not os.path.isdir(self.directory):
            if is_gui:
                return f"Error: The specified directory '{self.directory}' does not exist."
            else:
                sys.stderr.write(f"Error: The specified directory '{self.directory}' does not exist.\n")
                sys.stderr.flush()
                sys.exit(1)
        # Directory list asked for, list and exit
        elif self.dodir and os.path.isdir(self.directory):
            output = self.list_dir()
            if is_gui:
                return clean_ansi(output)
            else:
                safe_print_stdout(output)
                return

        # Proper arguments given , search for file
        else:
            found_files = self.find_files(self.directory, self.filename)
            self.found_files = found_files
            if found_files:
                if self.sortmod and (self.sortdir == "reverse"):
                    found_files.sort(key=lambda x: (x[4]), reverse=True)
                elif self.sortmod:
                    found_files.sort(key=lambda x: (x[4]))
                elif self.sortsize and (self.sortdir == "reverse"):
                    found_files.sort(key=lambda x: (x[2]), reverse=True)
                elif self.sortsize:
                    found_files.sort(key=lambda x: (x[2] ))
                elif self.sortalpha and (self.sortdir == "reverse"):
                     found_files.sort(key=lambda x: (x[1].casefold()), reverse=True)
                elif self.sortalpha:
                     found_files.sort(key=lambda x: (x[1].casefold()))
                # Sort direction only applies when no specific sort type was chosen
                if not (self.sortmod or self.sortsize or self.sortalpha):
                    if self.sortdir == "forward":
                        found_files.sort(key=lambda x: os.path.basename(x[0]).casefold())
                    elif self.sortdir == "reverse":
                        found_files.sort(key=lambda x: os.path.basename(x[0]).casefold(), reverse=True)
                if self.doexec or self.doexec_batch:
                    if is_gui:
                        # catch what the command prints and hand it back as text for the console
                        buf = io.StringIO()
                        with redirect_stdout(buf), redirect_stderr(buf):
                            self.run_exec(found_files, "stdout")
                        return buf.getvalue()
                    self.run_exec(found_files, self.output_file)
                elif self.tree:
                    tree_res = self.write_tree_out(found_files)
                    if is_gui:
                        return clean_ansi(tree_res)
                elif self.grep is not None and not self.docat:
                    output_rows = [f"{path}:{number}:{text}"
                                   for path, *_ in found_files
                                   for number, text in self.grep_matches[path]]
                    return self.write_out("\n".join(output_rows),
                                          raw_files=[f[0] for f in found_files])
                else:
                    output_rows = []
                    if self.verbose or self.do_long:
                        output_rows.append(f'{"Date":<21}{"Size":<12}{"Lines":<8}{"Words":<8}{"Chars":<8}{"File Path"}')
                    elif self.sortmod:
                        output_rows.append(f'{"Date":<21}{"File Path"}')
                    elif self.sortsize or self.size:
                        output_rows.append(f'{"Size":<12}{"File Path"}')
                    else:
                        output_rows.append("File Path")

                    for found in found_files:
                        path, fname, bsize, size, mod_time,file_hid, lines, words, chars = found
                        if (self.verbose or self.do_long) and not file_hid:
                            output_rows.append(f'{mod_time.strftime("%Y-%m-%d %H:%M:%S"):<21}{size:<12}{lines:<8}{words:<8}{chars:<8}{colorize(found[0], "blue")}')
                        elif (self.verbose or self.do_long) and file_hid:
                            output_rows.append(f'{mod_time.strftime("%Y-%m-%d %H:%M:%S"):<21}{size:<12}{lines:<8}{words:<8}{chars:<8}{colorize(found[0], "red")}')                                
                        elif self.sortmod:
                            output_rows.append(f'{mod_time.strftime("%Y-%m-%d %H:%M:%S"):<21}{colorize(found[0], "blue")}')
                        elif (self.size or self.sortsize) and file_hid:
                            output_rows.append(f'{size:<12}{colorize(found[0], "red")}')
                        elif (self.size or self.sortsize) and not file_hid:
                             output_rows.append(f'{size:<12}{colorize(found[0], "blue")}')                            
                        elif not file_hid:
                            output_rows.append(colorize(found[0], "blue"))
                        else:                        
                            output_rows.append(colorize(found[0], "red"))     
                    retval = (clean_ansi(self.write_out("\n".join(output_rows), raw_files=[f[0] for f in found_files])))
                    return(retval)

            else:
                if self.grep is not None:
                    message = (f"No text lines matching {self.grep!r} found in "
                               f"'{self.directory}' with the current file filters.")
                    if is_gui:
                        return message
                    safe_print_stderr(message + "\n")
                    return
                entity_type = "directories" if self.type == "dir" else "files"
                if is_gui:
                    return f"Error: No {entity_type} named '{self.filename}' found in directory '{self.directory}'." 
                else:
                    sys.stderr.write(f"Error: No {entity_type} named '{self.filename}' found in directory '{self.directory}'.\n")
                    sys.stderr.flush()



    def wide_formatter(self,prog):
        """Build a wide argparse help formatter.

        Args:
            prog (str): The program name shown in the help output.

        Returns:
            argparse.RawDescriptionHelpFormatter: A formatter that keeps the
                epilog layout and uses a 110-column width.
        """
        return argparse.RawDescriptionHelpFormatter(
            prog,
            width=110,
            max_help_position=46,
        )

    def parse_arguments(self):
        """Parse command-line arguments and set the matching attributes.

        Raises:
            SystemExit: If an argument is invalid, such as a value for ``-s``
                other than forward/reverse, a malformed or conflicting ``-S``
                size filter, or an unsupported output format.
        """
        parser = argparse.ArgumentParser(
            description="Search for files on various criteria",
            epilog="""\
    Usage: TkFileTool.py [OPTIONS] [pattern] [path]

    Arguments:
        [pattern]  exact file name or glob (* ? [abc]); optional with --grep, -E or -t
        [path]...  the root directories for the filesystem search (optional)

    Options:epil
        TkFileTool.py [opt. switches] <file name> [path] current directory used if not 
            given
        TkFileTool.py -n <file to search for>
        TkFileTool.py "view*.py" (wildcards * ? [abc] for partial names - quote them on 
            Mac/Linux)
        TkFileTool.py -o <output file name> (stdout default)
        TkFileTool.py -c (cat file contents if found)
        TkFileTool.py -E <extension> (filter results by file extension)
        TkFileTool.py --grep "keyword" -E txt,py [folder] (text-only content search)
        TkFileTool.py --grep "error*timeout?" --grep-glob -i "*.log" [folder]
            Grep prints path:line:text. -i applies to names and contents.
            Globs match within a line; UTF-8 and BOM-marked UTF-16/32 are supported.
            Binary/undecodable files are skipped. Tree, cat and command modes
            operate on the grep-matching files.
        TkFileTool.py -f <output file format>  (txt, csv, json, jsonl, yaml, yml)
        TkFileTool.py -d (return a dir of specified directory)
        TkFileTool.py -v (verbose output <file name , size, date>)
        TkFileTool.py -i (ignore case on matches)
        TkFileTool.py -sm (sort results by file modification time) **use -s forward/reverse 
            for direction**
        TkFileTool.py -sa (Sort results alphabetcially)
        TkFileTool.py -sz (sort results by file size) **use -s forward/reverse for direction**
        TkFileTool.py -p (find partial matches (like *filename*))
        TkFileTool.py -l (print file statistics <line count, word count, char count>)
        TkFileTool.py -H Search hidden files and directories
        TkFileTool.py -s <forward/reverse> List of files sorted forward or reverse
        TkFileTool.py -m <depth> Set maximum search depth (0 or not given = unlimited,
            1 = starting folder only)
        TkFileTool.py -e Exclude entries that match the given glob pattern
        TkFileTool.py -S Limit results based on the size of files using the format 
                <+-><NUM><UNIT>. 
                  '+': file size must be greater than or equal to this
                  '-': file size must be less than or equal to this

                  If neither '+' nor '-' is specified, file size must be exactly equal to this.
                  Use one + and one - together for a range: -S +10KB -S -20KB
                     'NUM':  The numeric size (e.g. 500)
                     'UNIT': The units for NUM. They are not case-sensitive.
                  Allowed unit values:
                      'Bs':   bytes
                      'KB':   kilobytes (base ten, 10^3 = 1000 bytes)
                      'MB':   megabytes
                      'GB':   gigabytes
                      'TB':   terabytes
                      'PB':   petabytes   

                      'KiB':  kilobytes (1024 bytes)
                      'MiB':  megabytes
                      'GiB':  gigabytes
                      'TiB':  terabytes
                      'PiB':  petabytes    
                  ** 2 -S arguments, one specifying a +<val> and the other a 
                        -<val> are allowed
                  ** However specifying 2, -S + or 2 -S - raise an ambiguous error  
                  ** specifying both is saying - if size > this AND < that, 
                        show it
        TkFileTool.py -x Execute a command for each search result
        TkFileTool.py -X Execute a command with all search results at once
        TkFileTool.py -T Display search results in a visual tree hierarchy
        TkFileTool.py -t Filter by type: file (f), directory (d/dir), symlink (l),
                        executable (x), empty (e), socket (s), pipe (p), char-device
                        (c), block-device (b)
         TkFileTool.py -h (display this help message)
    """,
           formatter_class=self.wide_formatter,
        )

        parser.add_argument(
                "-n",
              "--name",
              metavar="",
              help="\tname of file to search for",
       )
        parser.add_argument(
            "--grep", metavar="TEXT",
            help="Search text-file contents for TEXT (literal substring by default)")
        parser.add_argument(
            "--grep-glob", action="store_true",
            help="Use * ? [abc] [!abc] in --grep; match within each line")

        parser.add_argument(
            "-c",
            "--cat",
            action="store_true",
            help="Cat file contents if found",
        )

        parser.add_argument(
            "-gui",
            "--gui",
            action="store_true",
            help="run in gui mode",
        )

        parser.add_argument(
            "-o",
            "--outfile",
            metavar="",
            help="path and name of output file",
        )

        parser.add_argument(
            "-d",
            "--dir",
            action="store_true",
            help="\treturn a dir of specified directory",
        )

        parser.add_argument(
            "-f",
            "--format",
            metavar="",
            help="\tOutput file format (txt, csv, json, jsonl, yaml, yml)",
        )

        parser.add_argument(
            "-v",
            "--verbose",
            action="store_true",
            help="\tverbose output <file name , size, date>",
        )

        parser.add_argument(
            "-i",
            "--ignore",
            action="store_true",
            help="\tignore case on matches",
        )

        parser.add_argument(
            "-p",
            "--partial",
            action="store_true",
            help="\tfind partial matches (like *filename*)",
        )

        parser.add_argument(
            "-g",
            "--gitignore",
            nargs="?",
            const=True,
            metavar="PATH",
            default=True,
            help="discover .gitignore automatically, or use PATH or its directory explicitly",
        )

        parser.add_argument(
            "-ig",
            "--ignoregit",
            action="store_true",
            help="ignore .gitignore rules and search the complete directory tree",
        )

        parser.add_argument(
            "-l",
            "--long",
            action="store_true",
            help="print file statistics <line count, word count, char count>",
        )

        parser.add_argument(
            "-H",
            "--hidden",
            action="store_true",
            help="search will include hidden files",
        )

        parser.add_argument(
            "-sz",
            "--sortsize",
            action="store_true",
            help="sort results by file size",
        )

        parser.add_argument(
            "-sm",
            "--sortmod",
            action="store_true",
            help="sort results by file modification time",
        )

        parser.add_argument(
            "-sa",
            "--sortalpha",
            action="store_true",
            help="sort results by alphabet",
        )

        parser.add_argument(
            "-s",
            "--sortdir",
            metavar="",
            help="\t <forward/reverse>    output list of files will be sorted given direction)",
        )


        parser.add_argument(
            "-m",
            "--maxdepth",
            metavar="",
            help="\t <depth>            Set maximum search depth (0 or not given = unlimited, 1 = starting folder only)",
        )

        parser.add_argument(
            "-e",
            "--exclude",
            metavar="",
            action="append",
            help="\t <pattern>          Exclude entries that match the given glob pattern (repeatable)",
        )

        parser.add_argument(
            "-E",
            "--extension",
            metavar="",
            action="append",
            help="\t <ext>            Filter by extension: comma list and/or repeatable (-E txt,json -E .jpg)",
        )

        parser.add_argument(
            "-t",
            "--type",
            metavar="",
            help="\t<file type>       Filter by type: file (f), directory (d/dir), symlink (l)",
        )

        parser.add_argument(
            "-S",
            "--size",
            metavar="",
            action="append",
            help="-S [+/-]bytes[PB|TB|GB|MB|KB|BS|PiB|TiB|MiB|KiB|BiS]"
            ,
        )
        parser.add_argument(
            "-T",
            "--tree",
            action="store_true",
            help="Display search results in a visual tree hierarchy",
        )

        parser.add_argument(
            "--ascii",
            action="store_true",
            help=r"Use plain ASCII characters (|--, \--) for tree rendering",
        )

        parser.add_argument(
            "-x",
            "--execute",
            metavar="cmd",
            help="Execute a command for each search result",
        )

        parser.add_argument(
            "-X",
            "--exec-batch",
            metavar="cmd",
            help="Execute a command with all search results at once",
        )

        parser.add_argument("fname", nargs="?")                        # 1st bare word, optional with -E or -t
        parser.add_argument("path", nargs="?")                         # 2nd bare word, optional

        # Glue the -S value onto the switch so argparse doesn't treat "-600MB" as a new option
        argv = sys.argv[1:]
        i = 0
        while i < len(argv) - 1:
            if argv[i] == "--":
                break
            if argv[i] in ("-S", "--size"):
                argv[i:i + 2] = [f"--size={argv[i + 1]}"]
            i += 1
        args = parser.parse_args(argv)
        if args.grep == "":
            parser.error("--grep requires nonempty text")
        if args.grep_glob and args.grep is None:
            parser.error("--grep-glob requires --grep TEXT")
        if args.grep is not None and args.dir:
            parser.error("--grep cannot be combined with -d/--dir")
        self.grep = args.grep
        self.grep_glob = args.grep_glob
        self.grep_matches = {}
        if (args.grep is not None and args.name and args.fname is not None
                and args.path is None and os.path.isdir(args.fname)):
            args.path, args.fname = args.fname, None
        # With -E or -t the name pattern is optional: "TkFileTool.py -E txt,json [folder]" or "TkFileTool.py -t d [folder]" lists every match
        if (args.extension or args.type or args.grep is not None) and not args.name:
            if args.fname is not None and args.path is None and os.path.isdir(args.fname):
                args.path, args.fname = args.fname, None    # lone bare word is the folder
            if args.fname is None:
                args.fname = "*"
        elif args.fname is None and not args.name:
            parser.error("the following arguments are required: fname (or use -E, -t or --grep)")
        self.run_gui = args.gui if args.gui else False
        self.sortmod = args.sortmod if args.sortmod else False
        self.sortalpha = args.sortalpha if args.sortalpha else False
        self.sorted = "None"
        if self.sortalpha:
            self.sorted = "alpha"
        if self.sortmod:
            self.sorted = "mod"
        self.sortsize = args.sortsize if args.sortsize else False
        if self.sortsize:
            self.sorted = "size"
        if args.sortdir:
            direction = args.sortdir.strip().lower()[:1]
            if direction == "f":
                self.sortdir = "forward"
            elif direction == "r":
                self.sortdir = "reverse"
            else:
                parser.error(f"invalid value '{args.sortdir}' for -s (use forward or reverse)")
                self.sortdir = "None"       
        self.hidden = args.hidden if args.hidden else False
        try:
            self.maxdepth = int(args.maxdepth) if args.maxdepth else 0
        except ValueError:
            parser.error(f"invalid depth '{args.maxdepth}' for -m (use a whole number)")
        self.exclude = args.exclude if args.exclude else None
        # -e patterns reuse the .gitignore matcher, so "build/", "*.log" and "docs/*.md" all work
        self.exclude_rules = [(pat.strip(), False) for pat in (args.exclude or []) if pat.strip()]
        self.extension_rules = [e.strip().lstrip(".").lower()
                                for arg in (args.extension or []) for e in arg.split(",")
                                if e.strip().lstrip(".")]
        if self.extension_rules != []:
            self.filterby_ext = True
        else:
            self.extension_rules = None
            self.filterby_ext = False
        self.type = None
        if args.type:
            self.type = self.TYPE_ALIASES.get(args.type.strip().lower())
            if self.type is None:
                parser.error(f"invalid type '{args.type}' for -t (use f, d, l, x, e, s, p, c, or b)")
        # directories only show up in os.walk's dirs list, so -t needs to look there too
        self.type_wants_dirs = self.type in ("dir", "symlink", "empty")
        # -S can be given twice: one +<size> (lower limit) and one -<size> (upper limit)
        self.size_lower = None      # file must be >= this
        self.size_upper = None      # file must be <= this
        self.size_exact = None      # file must be == this
        for siz in (args.size or []):
            sign = siz[0] if siz[0] in ("+", "-") else ""
            nbytes = str_to_bytes(siz[1:] if sign else siz)
            if nbytes is None:
                parser.error(f"invalid size '{siz}' for -S (e.g. +15KB, -600MB, 2MiB, 100BS)")
            if self.size_exact is not None or (not sign and (self.size_lower is not None or self.size_upper is not None)):
                parser.error(f"-S {siz}: an exact size can't be combined with another -S")
            if sign == "+":
                if self.size_lower is not None:
                    parser.error(f"-S {siz}: -S +<size> already used. Duplicates are ambiguous.")
                self.size_lower = nbytes
            elif sign == "-":
                if self.size_upper is not None:
                    parser.error(f"-S {siz}: -S -<size> already used. Duplicates are ambiguous.")
                self.size_upper = nbytes
            else:
                self.size_exact = nbytes
        if self.size_lower is not None and self.size_upper is not None and self.size_lower > self.size_upper:
            parser.error("-S lower limit (+) is bigger than upper limit (-), nothing can match")
        self.size = bool(args.size)  # True when any size filter is active (shows the Size column)
    
        self.tree = args.tree if args.tree else False
        self.use_ascii = args.ascii if args.ascii else False
        self.execute = args.execute if args.execute else None
        self.exec_batch = args.exec_batch if args.exec_batch else None
        self.doexec = bool(self.execute)
        self.doexec_batch = bool(self.exec_batch)
        if self.doexec and self.doexec_batch:
            parser.error("cannot combine -x/--execute and -X/--exec-batch")
        self.do_long = args.long if args.long else False
        self.partial = args.partial if args.partial else False
        self.ignorecase = args.ignore if args.ignore else False
        self.filename = args.name if args.name else None
        self.filename = args.fname if args.fname else self.filename
        self.output_file = args.outfile if args.outfile else "stdout"
        self.docat = args.cat if args.cat else False
        self.dodir = args.dir if args.dir else False
        if self.dodir:
            self.directory = self.filename
        else:
              self.directory = args.path if args.path else "."  
        self.verbose = args.verbose if args.verbose else False
        self.format = args.format if args.format else None
        self.gitignore_file = args.gitignore
        self.ignoregit = args.ignoregit
        if self.format and self.format not in self.format_list:
            sys.stderr.write(f"Error: Invalid format '{self.format}'. Supported formats are: {', '.join(self.format_list)}.")
            sys.stderr.flush()
            sys.exit(1)

    def _load_gitignore(self, directory):
        """Load the first .gitignore found, or the explicitly supplied one.

        Populates ``gitignore_rules``, ``gitignore_file``, and
        ``gitignore_base``. Prints a warning to stderr and returns without
        loading rules if the file is missing or unreadable.

        Args:
            directory (str): The search root, used to discover a .gitignore
                when none was given explicitly.
        """
        # each scan starts clean: rules from an earlier search must not leak into this one
        if not hasattr(self, "_gitignore_arg"):
            self._gitignore_arg = self.gitignore_file      # what the user asked for (True or a path)
        self.gitignore_file = self._gitignore_arg
        self.gitignore_rules = []
        self.gitignore_base = None
        ignore_file = self.gitignore_file
        if isinstance(ignore_file, str):
            ignore_file = os.path.abspath(ignore_file)
            if os.path.isdir(ignore_file):
                ignore_file = os.path.join(ignore_file, ".gitignore")
            if not os.path.isfile(ignore_file):
                sys.stderr.write(f"Warning: gitignore file '{ignore_file}' was not found.\n")
                return
        elif ignore_file is True:
            search_directory = os.path.abspath(directory)
            candidates = []

            # Check the script and working-directory ancestry. This handles
            # invoking the script from above the repository, such as
            # `python Ron\Code\TkFileTool.py ...` from the user's home directory.
            discovery_starts = [
                os.path.abspath(os.path.dirname(__file__)),
                os.path.abspath(os.getcwd()),
            ]
            for discovery_start in discovery_starts:
                try:
                    starts_inside_search = (
                        os.path.normcase(os.path.commonpath([discovery_start, search_directory]))
                        == os.path.normcase(search_directory)
                    )
                except ValueError:
                    starts_inside_search = False
                if not starts_inside_search:
                    continue
                current = discovery_start
                while True:
                    candidates.append(os.path.join(current, ".gitignore"))
                    if current == search_directory:
                        break
                    parent = os.path.dirname(current)
                    if parent == current:
                        break
                    current = parent

            # If no repository rule was found, check the search root and its
            # parents without walking the tree first.
            current = search_directory
            while True:
                candidates.append(os.path.join(current, ".gitignore"))
                parent = os.path.dirname(current)
                if parent == current:
                    break
                current = parent

            ignore_file = next((candidate for candidate in candidates
                                if os.path.isfile(candidate)), None)
            if self.verbose and not ignore_file:
                sys.stderr.write(
                    "\nGitignore: checked these paths:\n  " +
                    "\n  ".join(candidates) + "\n"
                )
                sys.stderr.flush()
        else:
            return

        if not ignore_file:
            if self.verbose:
                sys.stderr.write("\nGitignore: no .gitignore found; searching without ignore rules\n")
                sys.stderr.flush()
            return

        self.gitignore_file = os.path.abspath(ignore_file)
        self.gitignore_base = os.path.dirname(self.gitignore_file)
        try:
            with open(self.gitignore_file, "r", encoding="utf-8") as ignore:
                for line in ignore:
                    line = line.rstrip("\r\n")
                    if not line or line.lstrip().startswith("#"):
                        continue
                    if line.startswith("\\#"):
                        line = line[1:]
                    negated = line.startswith("!")
                    if negated:
                        line = line[1:]
                    if line:
                        self.gitignore_rules.append((line, negated))
            if self.verbose:
                sys.stderr.write(
                    f"\nGitignore: loaded {len(self.gitignore_rules)} rules from {self.gitignore_file}\n"
                )
                sys.stderr.flush()
        except OSError as exc:
            sys.stderr.write(f"Warning: unable to read gitignore file '{self.gitignore_file}': {exc}\n")

    def _gitignored(self, path, is_dir=False):
        """Return whether a path is excluded by the loaded gitignore rules.

        Args:
            path (str): The file or directory path to test.
            is_dir (bool): Whether ``path`` is a directory. Defaults to False.

        Returns:
            bool: True if the last matching rule ignores the path, False if
                no rules are loaded or the path is not ignored.
        """
        if not self.gitignore_rules:
            return False
        return self._match_rules(path, self.gitignore_rules, self.gitignore_base)

    def _excluded(self, path):
        """Return whether a path matches a pattern given with -e.

        Uses the same glob rules as .gitignore, relative to the search root.

        Args:
            path (str): The file or directory path to test.

        Returns:
            bool: True if any -e pattern matches the path.
        """
        if not self.exclude_rules:
            return False
        return self._match_rules(path, self.exclude_rules, self.directory)

    def _match_rules(self, path, rules, base):
        """Apply gitignore-style rules to a path; the last matching rule wins.

        Args:
            path (str): The file or directory path to test.
            rules (list[tuple[str, bool]]): (pattern, negated) pairs.
            base (str): The directory the patterns are relative to.

        Returns:
            bool: True if the path ends up ignored by the rules.
        """
        try:
            relative = os.path.relpath(path, base).replace(os.sep, "/")
        except ValueError:      # path and base are on different drives, so the rules can't apply
            return False
        ignored = False
        for pattern, negated in rules:
            pattern = pattern.replace("\\", "/")
            directory_pattern = pattern.endswith("/")
            pattern = pattern.rstrip("/")
            anchored = pattern.startswith("/")
            pattern = pattern.lstrip("/")
            if directory_pattern:
                # An unanchored directory rule applies to matching directory
                # names anywhere in the search tree, including above the repo.
                if "/" in pattern or anchored:
                    matches = (relative == pattern or
                               relative.startswith(pattern + "/"))
                else:
                    parts = relative.split("/")
                    basename = os.path.basename(os.path.normpath(path))
                    matches = (fnmatch.fnmatchcase(basename, pattern) or
                               any(fnmatch.fnmatchcase(part, pattern)
                                   for part in parts if part not in ("", "..")))
            elif "/" in pattern or anchored:
                matches = fnmatch.fnmatchcase(relative, pattern)
            else:
                matches = any(fnmatch.fnmatchcase(part, pattern)
                              for part in relative.split("/"))
            if matches:
                ignored = not negated
        return ignored

    def count_file_contents(self, path):
        """Count the lines, words, and characters in a file.

        Args:
            path (str): The path to the file.

        Returns:
            tuple[int, int, int]: The line, word, and character counts, or
                (0, 0, 0) if the file cannot be read.
        """
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                contents = f.read()
                lines = contents.count("\n") + 1 if contents else 0
                words = len(contents.split())
                chars = len(contents)
                return lines, words, chars
        except Exception as e:
#            if self.verbose:
#                sys.stderr.write(f"Error reading {path}: {e}\n")
#                sys.stderr.flush()
            return 0, 0, 0

    def get_extension(self, filename):
        """Return the extension of a file name.

        Args:
            filename (str): The file name to inspect.

        Returns:
            str: The extension without leading dot, or empty string if none.
        """
        ext = os.path.splitext(filename)[1]
        return ext.lstrip(".").lower() if ext else ""

    def matches_type(self, path, mode):
        """Return whether a path matches the type chosen with -t.

        Args:
            path (str): The path to test.
            mode (int): The ``st_mode`` of the path, taken without following
                symlinks.

        Returns:
            bool: True if no -t filter is active or the path is of the
                requested type.
        """
        if self.type is None:
            return True
        if self.type == "file":
            return stat.S_ISREG(mode)
        if self.type == "dir":
            return stat.S_ISDIR(mode)
        if self.type == "symlink":
            return stat.S_ISLNK(mode)
        if self.type == "socket":
            return stat.S_ISSOCK(mode)
        if self.type == "pipe":
            return stat.S_ISFIFO(mode)
        if self.type == "char":
            return stat.S_ISCHR(mode)
        if self.type == "block":
            return stat.S_ISBLK(mode)
        if self.type == "executable":
            if not stat.S_ISREG(mode):
                return False
            if os.name == "nt":
                # Windows has no execute bit; go by the PATHEXT extensions
                pathext = os.environ.get("PATHEXT", ".EXE;.BAT;.CMD;.COM").lower().split(";")
                return os.path.splitext(path)[1].lower() in pathext
            return os.access(path, os.X_OK)
        if self.type == "empty":
            if stat.S_ISREG(mode):
                return os.path.getsize(path) == 0
            if stat.S_ISDIR(mode):
                try:
                    return not os.listdir(path)
                except OSError:
                    return False
            return False
        return False

    def _is_hidden_entry(self, path, name=None, statinfo=None):
        """Return whether an entry is hidden (starts with a dot or has hidden attribute)."""
        basename = name if name is not None else os.path.basename(path)
        if basename.startswith("."):
            return True
        if os.name == "nt":
            if statinfo is not None and hasattr(statinfo, "st_file_attributes"):
                return bool(statinfo.st_file_attributes & FILE_ATTRIBUTE_HIDDEN)
            try:
                attrs = os.stat(path).st_file_attributes
                return bool(attrs & FILE_ATTRIBUTE_HIDDEN)
            except (OSError, AttributeError):
                pass
        return False

    def find_files(self, directory, filename):
        """Recursively search a directory for files matching a name or glob.

        Applies the depth, gitignore, hidden, extension, and size filters
        configured from the command line.

        Args:
            directory (str): The directory to search in.
            filename (str): The file name or glob pattern to search for.

        Returns:
            list[tuple]: One tuple per match, containing (path, size in
                bytes, size string, modification time, line count, word
                count, character count).
        """

        found_files = []
        self.grep_matches = {}
        grep = self.grep
        grep_glob = self.grep_glob
        ignorecase = self.ignorecase
        if self.ignoregit:
            if self.verbose:
                sys.stderr.write("\nGitignore: bypassed; searching the complete directory tree\n")
                sys.stderr.flush()
        else:
            self._load_gitignore(directory)
        if self.partial:
            filename = f"*{filename}*"
        want = filename.lower() if self.ignorecase else filename
        wild = any(c in filename for c in "*?[")         # glob pattern like *.py or view*
        for root, dirs, files in os.walk(directory):      # os.walk already goes into every subfolder

            if not self.hidden:
                dirs[:] = [d for d in dirs if not self._is_hidden_entry(os.path.join(root, d), d)]
 
            listed_dirs = list(dirs)    # -t d/l/e still match these even when we stop descending
            if self.maxdepth > 0:
                # level 1 is the starting directory itself, measured from where the search began
                rel = os.path.relpath(root, directory)
                level = 1 if rel == "." else rel.count(os.sep) + 2
                if level >= self.maxdepth:
                    dirs.clear()
            if not self.ignoregit:
                ignored_dirs = [d for d in dirs
                                if self._gitignored(os.path.join(root, d), is_dir=True)]
                if self.verbose and ignored_dirs:
                    sys.stderr.write(
                        f"\nGitignore: pruning from {root}: {', '.join(ignored_dirs)}\n"
                    )
                    sys.stderr.flush()
                dirs[:] = [d for d in dirs
                           if not self._gitignored(os.path.join(root, d), is_dir=True)]
            if self.exclude_rules:
                dirs[:] = [d for d in dirs if not self._excluded(os.path.join(root, d))]
            for f in (files + listed_dirs if self.type_wants_dirs else files):
                path = os.path.join(root, f)
                file_sz = -1
                try:
                    statinfo = os.stat(path)
                    # lstat so a symlink reports as a link, not as its target
                    file_mode = os.lstat(path).st_mode
                except OSError:
                    if self.type == "symlink":
                        # a broken link can't be stat'ed but is still a link
                        try:
                            statinfo = os.lstat(path)
                            file_mode = statinfo.st_mode
                        except OSError:
                            continue
                    else:
#                        sys.stderr.write(f"Error reading file stats for {path}: skipping\n")
#                        sys.stderr.flush()
                        continue
                file_sz = statinfo.st_size
                mod_time = datetime.fromtimestamp(statinfo.st_mtime)
#                mod_time = statinfo.st_mtime
                file_sz = float(f'{file_sz}')
                file_sz_str = bytes_to_str(file_sz)
                self.file_hid = self._is_hidden_entry(path, f, statinfo)

                if not self.matches_type(path, file_mode):
                    continue
                if self.filterby_ext and not stat.S_ISDIR(file_mode):    # extensions never apply to folders
                    matched = False
#                    breakpoint()
                    if self.extension_rules is not None:                   
                        for extension in self.extension_rules:
                            if self.filterby_ext and (self.get_extension(f).lower() == extension.lower()):
                                matched = True
                        if not matched:
                            continue
                    
                if self.size_lower is not None and file_sz < self.size_lower:
                    continue
                if self.size_upper is not None and file_sz > self.size_upper:
                    continue
                if self.size_exact is not None and file_sz != self.size_exact:
                    continue
                if not self.hidden and self.file_hid:   
                    continue   
                if not self.ignoregit and self._gitignored(path, is_dir=stat.S_ISDIR(file_mode)):
                    continue
                if self._excluded(path):
                    continue
                have = f.lower() if self.ignorecase else f
                if fnmatch.fnmatchcase(have, want) if wild else have == want:
                        if grep is not None:
                            if not stat.S_ISREG(file_mode):
                                continue
                            matches = grep_text_file(path, grep, grep_glob, ignorecase)
                            if not matches:
                                continue
                            self.grep_matches[path] = matches
                        if stat.S_ISREG(file_mode) and (self.do_long or self.verbose):
                            lines, words, chars = self.count_file_contents(path)
                        else:
                            # skip counting when not needed, or for dirs/pipes/devices
                            lines = words = chars = 0
                        found_files.append((path,f, file_sz,file_sz_str,  mod_time, self.file_hid, lines, words, chars))    # f = name as it is on disk
            if self.verbose:
                sys.stderr.write(f"\rSearching in: {root} ...\n")
                sys.stderr.flush()
        return found_files 

    def find_duplicates(self, directory, progress=None, stop=None):
        """Find files with identical contents (names are ignored).

        Honours the same hidden, depth, gitignore, exclude and size filters as
        find_files. Three passes keep it fast: group by exact size, then by a
        hash of the first 64 KB, then by a full SHA-256 of what is left.

        Args:
            directory (str): Folder to scan.
            progress (callable | None): Called with a status string now and then.
            stop (threading.Event | None): Set it to end the scan early; sets found so far are returned.

        Returns:
            list[list[tuple]]: One list per duplicate set, biggest wasted space
                first; each entry is (path, size in bytes, modification time).
        """
        import hashlib
        saved_directory = self.directory
        self.directory = directory      # relative -e patterns are measured from the scanned folder
        try:
            return self._find_duplicates(directory, progress, hashlib, stop)
        finally:
            self.directory = saved_directory

    def _find_duplicates(self, directory, progress, hashlib, stop):
        if not self.ignoregit:
            self._load_gitignore(directory)
        ext_set = {e.lower() for e in (self.extension_rules or [])} if self.filterby_ext else set()
        by_size = {}
        seen = 0
        for root, dirs, files in os.walk(directory):
            if stop is not None and stop.is_set():
                break
            if not self.hidden:
                dirs[:] = [d for d in dirs if not self._is_hidden_entry(os.path.join(root, d), d)]
            if self.maxdepth > 0:
                rel = os.path.relpath(root, directory)
                level = 1 if rel == "." else rel.count(os.sep) + 2
                if level >= self.maxdepth:
                    dirs.clear()
            if not self.ignoregit:
                dirs[:] = [d for d in dirs if not self._gitignored(os.path.join(root, d), is_dir=True)]
            if self.exclude_rules:
                dirs[:] = [d for d in dirs if not self._excluded(os.path.join(root, d))]
            if progress:
                progress(f"Scanning ({seen:,} files so far): {root}")
            for f in files:
                path = os.path.join(root, f)
                try:
                    st = os.lstat(path)
                except OSError:
                    continue
                seen += 1
                if not stat.S_ISREG(st.st_mode) or st.st_size == 0:    # skip links, devices, empty files
                    continue
                if not self.hidden and self._is_hidden_entry(path, f, st):
                    continue
                if not self.ignoregit and self._gitignored(path, is_dir=False):
                    continue
                if self._excluded(path):
                    continue
                if self.size_lower is not None and st.st_size < self.size_lower:
                    continue
                if self.size_upper is not None and st.st_size > self.size_upper:
                    continue
                if self.size_exact is not None and st.st_size != self.size_exact:
                    continue
                if self.filterby_ext and self.get_extension(f).lower() not in ext_set:
                    continue
                by_size.setdefault(st.st_size, []).append((path, st.st_size, datetime.fromtimestamp(st.st_mtime)))

        def digest(path, limit=None):
            h = hashlib.sha256()
            try:
                with open(path, "rb") as fh:
                    if limit:
                        h.update(fh.read(limit))
                    else:
                        for block in iter(lambda: fh.read(1 << 20), b""):
                            h.update(block)
            except OSError:
                return None
            return h.hexdigest()

        sets = []
        todo = [g for g in by_size.items() if len(g[1]) > 1]
        for n, (size, group) in enumerate(todo, 1):
            if stop is not None and stop.is_set():
                break
            if progress:
                progress(f"Comparing group {n:,} of {len(todo):,}: {len(group)} files of {bytes_to_str(size)}")
            by_head = {}
            for entry in group:
                d = digest(entry[0], 65536)
                if d:
                    by_head.setdefault(d, []).append(entry)
            for head_group in by_head.values():
                if len(head_group) < 2:
                    continue
                by_full = {}
                for entry in head_group:
                    # a file of 64 KB or less was already fully hashed in the first pass
                    key = digest(entry[0]) if size > 65536 else "small"
                    if key:
                        by_full.setdefault(key, []).append(entry)
                sets.extend(g for g in by_full.values() if len(g) > 1)
        sets.sort(key=lambda g: g[0][1] * (len(g) - 1), reverse=True)
        return sets

    def list_dir(self):
        """List the non-hidden contents of ``self.directory``.

        Returns:
            str: One line per entry, with its modification time, size in
                bytes, and name.
        """
       
        ret_str = ""
        for f in os.listdir(self.directory):
            if not f.startswith('.'):
                full = os.path.join(self.directory, f)
                try:
                    st = os.stat(full)
                except OSError:
                    try:
                        st = os.lstat(full)     # broken link: still list it
                    except OSError:
                        continue
                modified = datetime.fromtimestamp(st.st_mtime).strftime("%m/%d/%Y %I:%M %p")
                ret_str += f"{modified}\t{st.st_size:>15}\t {f}\n"

        return ret_str
      
    def write_out(self, inp_str, raw_files=None):
        """Write output to the chosen file, format, or stdout.

        When ``cat`` mode is on, file paths are read and their contents
        are appended.

        Args:
            inp_str (str): The text or lines to write out.
            raw_files (list[str] | None): Clean list of matching file paths (uncolored).
        """
        if self.docat:
            file_list = raw_files if raw_files is not None else [f for f in inp_str.splitlines() if os.path.isfile(f)]
            out_buff = ""
            for file in file_list:
                try:
                    with open(file, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read()
                    out_buff += f'\n\n#--- Contents of {file} ---\n' + content
                except Exception as e:
#                    safe_print_stderr(f"Error reading {file}: {e}\n")
                    pass
            payload = out_buff
        else:
            payload = inp_str

        # Structured export formats
        if self.format and self.format != "None":
            import re
            ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
            clean_payload = ansi_escape.sub('', payload)
            lines = clean_payload.splitlines()
            if self.format in ("json", "jsonl"):
                import json
                formatted = json.dumps(lines, indent=2) if self.format == "json" else "\n".join(json.dumps(l) for l in lines)
            elif self.format in ("yaml", "yml"):
                import yaml
                formatted = yaml.dump(lines)
            elif self.format == "csv":
                import csv
                import io
                buf = io.StringIO()
                writer = csv.writer(buf)
                for l in lines:
                    writer.writerow([l])
                formatted = buf.getvalue()
            else:  # txt

                formatted = payload # Was payload

 #           if self.run_gui:
 #               return (inp_str)
            if self.output_file == "stdout":
                if not self.run_gui:
                    safe_print_stdout(formatted + "\n")
                return inp_str
            else:
                base_out = os.path.splitext(self.output_file)[0]
                target_file = f"{base_out}.{self.format}"
                try:
                    with open(target_file, "w", encoding="utf-8", errors="replace") as f:
                        f.write(formatted)
                except OSError as e:
                    safe_print_stderr(f"Error writing to {target_file}: {e}\n")
                return inp_str

        # Plain output
#        if self.run_gui:
#            return payload #       if payload and not payload.endswith("\n"
        if self.output_file == "stdout":
            if not self.run_gui:
                safe_print_stdout(payload + "\n" if payload and not payload.endswith("\n") else payload)
        else:
            try:
                with open(self.output_file, "w", encoding="utf-8", errors="replace") as f:
                    f.write(payload + "\n" if payload and not payload.endswith("\n") else payload)
            except OSError as e:
                safe_print_stderr(f"Error writing to {self.output_file}: {e}\n")
        return payload

    def write_tree_out(self, found_files):
        """Render search results as a visual directory tree hierarchy."""
        tree = {}
        base_dir = os.path.abspath(self.directory)
        for item in found_files:
            path = item[0]
            abs_p = os.path.abspath(path)
            try:
                rel = os.path.relpath(abs_p, base_dir)
            except ValueError:
                rel = path
            parts = rel.split(os.sep)

            curr = tree
            for part in parts[:-1]:
                if part not in curr:
                    curr[part] = {"__meta__": None, "__children__": {}}
                curr = curr[part]["__children__"]

            leaf = parts[-1]
            if leaf not in curr:
                curr[leaf] = {"__meta__": item, "__children__": {}}
            else:
                curr[leaf]["__meta__"] = item
        if self.run_gui:
            root_label = self.directory
        else:
            root_label = colorize(self.directory, "blue") if self.output_file == "stdout" else self.directory
        lines = [root_label]

        def _subtree_stats(node):
            """(newest mod time, total bytes) of a node and everything under it."""
            newest, total = None, 0
            meta = node["__meta__"]
            if meta is not None:
                newest, total = meta[4], meta[2]   # meta[4]=mod_time, meta[2]=bsize
            for child in node["__children__"].values():
                c_new, c_tot = _subtree_stats(child)
                total += c_tot
                if c_new is not None and (newest is None or c_new > newest):
                    newest = c_new
            return newest, total

        def _render_node(node_dict, prefix=""):
            if self.sortmod or self.sortsize or self.sortalpha:
                # same directions as the flat listing: mod = newest first (reverse = oldest first),
                # size = smallest first (reverse = largest first); folders rank by what's inside them
                stats = {k: _subtree_stats(v) for k, v in node_dict.items()}
                rev = (self.sortdir == "reverse")
                if self.sortmod:
                    sorted_keys = sorted(node_dict, key=lambda k: (stats[k][0] is None, stats[k][0]),
                                         reverse=not rev)
                elif self.sortalpha:
                    sorted_keys = sorted(node_dict, key=lambda k: k.casefold(), reverse=rev)
                else:
                    sorted_keys = sorted(node_dict, key=lambda k: stats[k][1], reverse=rev)
            else:
                sorted_keys = sorted(
                    node_dict.keys(),
                    key=lambda s: (not bool(node_dict[s]["__children__"]), s.casefold())
                )
            for i, name in enumerate(sorted_keys):
                is_last = (i == len(sorted_keys) - 1)
                if self.use_ascii:
                    connector = "\\-- " if is_last else "|-- "
                    sub_indent = "    " if is_last else "|   "
                else:
                    connector = "└── " if is_last else "├── "
                    sub_indent = "    " if is_last else "│   "

                meta = node_dict[name]["__meta__"]
                meta_str = ""
                if (self.verbose or self.do_long) and meta is not None:
                    # meta = (path, fname, bsize, size_str, mod_time, file_hid, lines, words, chars)
                    _, _, _, size_str, _, _, lines_cnt, words_cnt, _ = meta
                    if os.path.isfile(meta[0]):
                        meta_str = f" [{size_str.strip()}, {lines_cnt} lines, {words_cnt} words]"
                    else:
                        meta_str = f" [{size_str.strip()}]"
                    meta_str += f" [{meta[4].strftime('%Y-%m-%d %H:%M:%S')}]"
                elif (self.size or self.sortsize) and meta is not None:
                    _, _, _, size_str, _, _, _, _, _ = meta
                    meta_str = f" [{size_str.strip()}]"
                elif self.sortmod and meta is not None:
                    meta_str = f" [{meta[4].strftime('%Y-%m-%d %H:%M:%S')}]"

                is_dir_entry = bool(node_dict[name]["__children__"]) or (meta and os.path.isdir(meta[0]))
                display_name = colorize(name, "blue") if is_dir_entry and self.output_file == "stdout" else name
                lines.append(f"{prefix}{connector}{display_name}{meta_str}")

                children = node_dict[name]["__children__"]
                if children:
                    _render_node(children, prefix + sub_indent)

        _render_node(tree)
        return self.write_out("\n".join(lines))

    def get_summary(self, elapsed=None):
        """Build a descriptive summary of the search criteria and results."""
        total = len(self.found_files)
        parts = []

        if total == 0:
            count_str = "0 results found"
        elif total == 1:
            is_d = os.path.isdir(self.found_files[0][0]) or (self.type in ("d", "dir"))
            count_str = f"1 {'directory' if is_d else 'file'} found"
        else:
            num_dirs = sum(1 for f in self.found_files if os.path.isdir(f[0]) or (self.type in ("d", "dir")))
            num_files = total - num_dirs
            if num_dirs == 0:
                count_str = f"{total} files found"
            elif num_files == 0:
                count_str = f"{total} directories found"
            else:
                count_str = f"{total} results ({num_files} files, {num_dirs} dirs)"
        parts.append(count_str)

        norm_dir = os.path.normpath(self.directory)
        parts.append(f"in '{norm_dir}'")

        if elapsed is not None:
            time_str = f"{elapsed:.2f}s" if isinstance(elapsed, (int, float)) else str(elapsed)
            parts.append(f"({time_str})")

        criteria = []
        if self.filename and self.filename != "*":
            criteria.append(f"pattern: '{self.filename}'")
        if self.grep is not None:
            line_count = sum(len(lines) for lines in self.grep_matches.values())
            criteria.append(f"grep {'glob' if self.grep_glob else 'literal'}: {self.grep!r}"
                            f" ({line_count} matching lines)")
        if self.type:
            type_names = {
                "f": "regular files", "file": "regular files",
                "d": "directories", "dir": "directories",
                "l": "symlinks", "symlink": "symlinks",
                "x": "executables", "executable": "executables",
                "e": "empty entries", "empty": "empty entries"
            }
            criteria.append(f"filtered by {type_names.get(self.type.lower(), self.type)}")
        if self.filterby_ext:
            criteria.append(f"ext: {','.join(self.extension_rules)}")
        if self.maxdepth > 0:
            criteria.append(f"maxdepth: {self.maxdepth}")
        if self.size_lower is not None or self.size_upper is not None or self.size_exact is not None:
            size_conds = []
            if self.size_lower is not None: size_conds.append(f">={bytes_to_str(self.size_lower)}")
            if self.size_upper is not None: size_conds.append(f"<={bytes_to_str(self.size_upper)}")
            if self.size_exact is not None: size_conds.append(f"=={bytes_to_str(self.size_exact)}")
            criteria.append(f"size: {', '.join(size_conds)}")
        if self.sortmod:
            criteria.append("sorted by mod time" + (" (reverse)" if self.sortdir == "reverse" else ""))
        elif self.sortsize:
            criteria.append("sorted by file size" + (" (reverse)" if self.sortdir == "reverse" else ""))
        elif self.sortalpha:
            criteria.append("sorted by alphabet" + (" (reverse)" if self.sortdir == "reverse" else ""))
        elif self.sortdir:
            criteria.append(f"sorted {self.sortdir}")
        if self.hidden:
            criteria.append("including hidden")
        if self.ignoregit:
            criteria.append("bypassing .gitignore")
        if self.tree:
            criteria.append("tree view")

        summary = " ".join(parts)
        if criteria:
            summary += f" | {', '.join(criteria)}"
        return summary

def main():
    """Run the file search and print the elapsed time and summary."""
    app = Manipulate_files()
    elapsed = getattr(app.__init__, "elapsed", None)
    summary = app.get_summary(elapsed)
    if app.doexec or app.doexec_batch or app.output_file != "stdout":
        safe_print_stderr(summary + "\n")
    else:
        safe_print_stdout(summary + "\n")

if __name__ == "__main__":
    main()
