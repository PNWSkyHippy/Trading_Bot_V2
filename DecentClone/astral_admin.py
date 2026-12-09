"""Local encrypted Astral Drift file editor. Uses the game's Node/WebCrypto bridge."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from datetime import datetime


class AstralAdmin:
    def __init__(self, root):
        self.root = root
        self.root.title("Astral Drift — Encrypted File Administration")
        self.root.geometry("1080x780")
        self.filename = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.kind = tk.StringVar(value="save")
        self.status = tk.StringVar(value="Open an encrypted game save or map sequence. Edit its JSON, then re-encrypt.")
        toolbar = ttk.Frame(root, padding=10)
        toolbar.pack(fill="x")
        self.buttons = []
        for label, action in [("Open & decrypt", self.open_file), ("Save encrypted", self.save_file), ("Save encrypted as…", lambda: self.save_file(True))]:
            button = ttk.Button(toolbar, text=label, command=action)
            button.pack(side="left", padx=5)
            self.buttons.append(button)
        ttk.Label(toolbar, text="File type:").pack(side="left", padx=(20, 5))
        self.kind_select = ttk.Combobox(toolbar, textvariable=self.kind, values=("save", "campaign"), state="readonly", width=12)
        self.kind_select.pack(side="left")
        password_row = ttk.Frame(root, padding=(15, 0, 15, 10))
        password_row.pack(fill="x")
        ttk.Label(password_row, text="Save passphrase (8+ characters; map sequences use the local signing key):").pack(side="left")
        self.password = ttk.Entry(password_row, show="•", width=34)
        self.password.pack(side="left", padx=8)
        frame = ttk.Frame(root, padding=(15, 0, 15, 5))
        frame.pack(fill="both", expand=True)
        self.editor = tk.Text(frame, wrap="none", undo=True, font=("Consolas", 11))
        vertical = ttk.Scrollbar(frame, command=self.editor.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=self.editor.xview)
        self.editor.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        vertical.pack(side="right", fill="y")
        horizontal.pack(side="bottom", fill="x")
        self.editor.pack(fill="both", expand=True)
        ttk.Label(root, textvariable=self.status, padding=12, wraplength=1000).pack(fill="x")
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def request(self, payload):
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node.js was not found. Install Node.js or run this utility where node is on PATH.")
        helper = Path(__file__).resolve().with_name("admin_files.js")
        result = subprocess.run(
            [node, str(helper)], input=json.dumps(payload), text=True, encoding="utf-8",
            capture_output=True, timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            response = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("The encryption bridge did not return a valid response.") from exc
        if result.returncode or "error" in response:
            raise RuntimeError(response.get("error", "The encryption operation failed."))
        return response

    def run(self, task, success):
        if self.busy:
            return
        self.busy = True
        for button in self.buttons:
            button.configure(state="disabled")
        self.editor.configure(state="disabled")
        self.password.configure(state="disabled")
        self.kind_select.configure(state="disabled")
        self.status.set("Working…")
        future = self.worker.submit(task)

        def poll():
            if not future.done():
                self.root.after(75, poll)
                return
            self.busy = False
            for button in self.buttons:
                button.configure(state="normal")
            self.editor.configure(state="normal")
            self.password.configure(state="normal")
            self.kind_select.configure(state="readonly")
            try:
                success(future.result())
            except Exception as exc:
                self.status.set(str(exc))
                messagebox.showerror("Astral Drift administration", str(exc), parent=self.root)

        self.root.after(75, poll)

    def open_file(self):
        if self.editor.edit_modified() and not messagebox.askokcancel("Unsaved edits", "Discard the current unsaved edits and open another file?", parent=self.root):
            return
        filename = filedialog.askopenfilename(parent=self.root, title="Open encrypted Astral Drift file", filetypes=[("Astral Drift JSON", "*.json"), ("All files", "*.*")])
        if not filename:
            return
        payload = {"operation": "open", "filename": filename, "passphrase": self.password.get()}

        def loaded(response):
            self.filename = Path(filename)
            self.kind.set(response["kind"])
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", response["text"])
            self.editor.edit_reset()
            self.editor.edit_modified(False)
            self.status.set(f"Decrypted {filename}. Editing plaintext in this window; no plaintext copy was written.")

        self.run(lambda: self.request(payload), loaded)

    def save_file(self, save_as=False):
        filename = self.filename
        if save_as or filename is None:
            selected = filedialog.asksaveasfilename(parent=self.root, title="Save encrypted Astral Drift file", defaultextension=".json",
                initialfile=filename.name if filename else ("campaign.json" if self.kind.get() == "campaign" else "pilot.astral.json"), filetypes=[("Encrypted JSON", "*.json")])
            if not selected:
                return
            filename = Path(selected)
        payload = {"operation": "encrypt", "kind": self.kind.get(), "text": self.editor.get("1.0", "end-1c"), "passphrase": self.password.get()}

        def task():
            response = self.request(payload)
            backup = None
            if filename.exists():
                backup = filename.with_name(filename.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
                shutil.copy2(filename, backup)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=filename.parent, delete=False) as output:
                    temporary = Path(output.name)
                    output.write(response["encrypted"])
                os.replace(temporary, filename)
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()
            return backup

        def saved(backup):
            self.filename = filename
            self.editor.edit_modified(False)
            self.status.set(f"Encrypted file saved: {filename}" + (f". Previous encrypted file backed up: {backup.name}" if backup else ""))

        self.run(task, saved)

    def close(self):
        if self.busy:
            self.status.set("Finish the current file operation before closing.")
            return
        if self.editor.edit_modified() and not messagebox.askokcancel("Unsaved edits", "Close without saving the current edits?", parent=self.root):
            return
        self.password.delete(0, "end")
        self.worker.shutdown(wait=False)
        self.root.destroy()


if __name__ == "__main__":
    app_root = tk.Tk()
    AstralAdmin(app_root)
    app_root.mainloop()
