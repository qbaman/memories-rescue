import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from tkinterdnd2 import TkinterDnD, DND_FILES

from guide import help_export, phone
from rescue import friendly, process
from scan import scan, Cancelled

INK = '#19302f'
MINT = '#d9f4e6'
PAPER = '#f6f7f3'
GREEN = '#11604d'


class App:
    def __init__(self, root):
        self.root = root
        root.title('Memories Rescue   /   0.1')
        root.configure(bg=PAPER)
        root.minsize(720, 610)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.busy = self.closing = False
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.plan = None
        self.keep = tk.BooleanVar()
        self.controls = []

        header = tk.Frame(root, bg=INK, padx=28, pady=18)
        header.pack(fill='x')
        tk.Label(header, text='Memories Rescue', bg=INK, fg='white',
                 font=('Segoe UI', 20, 'bold')).pack(side='left')
        for label, action in [('Get it on your phone', phone), ('Export help', help_export)]:
            tk.Button(header, text=label, command=action, relief='flat', bg=INK, fg=MINT,
                      font=('Segoe UI', 10), cursor='hand2').pack(side='right', padx=4)

        self.body = tk.Frame(root, bg=PAPER, padx=28, pady=18)
        self.body.pack(fill='both', expand=True)
        self.label('100% local   •   No uploads, accounts, analytics or network calls', 10)
        self.panel = tk.Frame(self.body, bg='white', padx=18, pady=14)
        self.panel.pack(fill='both', expand=True, pady=12)
        self.status = self.label('Your original files stay untouched.', 10)
        self.bar = ttk.Progressbar(self.body)
        self.bar.pack(fill='x', pady=10)
        self.actions = tk.Frame(self.body, bg=PAPER)
        self.actions.pack(fill='x')
        self.home()
        root.drop_target_register(DND_FILES)
        root.dnd_bind('<<Drop>>', lambda e: self.intake(root.tk.splitlist(e.data)))
        self.poll()

    def label(self, text, size, parent=None):
        parent = parent or self.body
        widget = tk.Label(parent, text=text, bg=parent['bg'], fg=INK, wraplength=640,
                          justify='left', font=('Segoe UI', size, 'bold' if size > 12 else 'normal'))
        widget.pack(anchor='w', pady=3)
        return widget

    def button(self, text, command, primary=False):
        button = tk.Button(self.actions, text=text, command=command, bg=GREEN if primary else MINT,
                           fg='white' if primary else INK, font=('Segoe UI', 11, 'bold'),
                           relief='flat', padx=17, pady=9, cursor='hand2')
        button.pack(side='right' if primary else 'left', padx=3)
        self.controls.append(button)
        return button

    def reset(self):
        for parent in (self.panel, self.actions):
            for child in parent.winfo_children():
                child.destroy()
        self.controls.clear()

    def home(self):
        self.reset()
        self.plan = None
        self.bar['value'] = 0
        self.status['text'] = 'Your original files stay untouched.'
        self.panel.configure(bg=MINT)
        self.label('01   /   SELECT YOUR EXPORT', 10, self.panel)
        self.label('Drop your ZIP files here', 21, self.panel)
        self.label('Include every part of your Snapchat My Data export together. '
                   'You can also drop an extracted folder.', 12, self.panel)
        self.label('You’ll review the dates, duplicates and missing files before anything is written.',
                   11, self.panel)
        self.button('Choose folder', lambda: self.intake([filedialog.askdirectory()]))
        self.button('Choose ZIP files', lambda: self.intake(filedialog.askopenfilenames(
            filetypes=[('My Data ZIP files', '*.zip')])), True)

    def intake(self, paths):
        if paths and paths[0] and not self.busy:
            self.home()
            self.start(scan, paths)

    def review(self, plan):
        self.reset()
        self.plan = plan
        self.panel.configure(bg='white')
        self.label('02   /   REVIEW YOUR EXPORT', 10, self.panel)
        grid = tk.Frame(self.panel, bg='white')
        grid.pack(fill='x', pady=6)
        for i, (name, value) in enumerate(plan.summary()):
            cell = tk.Frame(grid, bg='white')
            cell.grid(row=i//3, column=i%3, sticky='nw', padx=(0, 12))
            grid.columnconfigure(i%3, weight=1)
            self.label(name, 9, cell)
            self.label(str(value), 13, cell)
        if plan.warnings:
            self.label(' '.join(dict.fromkeys(plan.warnings))[:350], 10, self.panel)
        tk.Checkbutton(self.panel, text='Also keep a clean copy of each captioned photo',
                       variable=self.keep, bg='white', fg=INK).pack(anchor='w')
        self.status['text'] = 'Missing or undated files will be skipped. Available GPS is included in photos.'
        self.button('Start over', self.home)
        self.button('Choose output…', self.confirm, True)

    def confirm(self):
        output = filedialog.askdirectory(title='Choose a local output folder')
        if output and messagebox.askokcancel('Restore Memories', f'Write dated copies and a report to\n{output}?'):
            self.start(process, self.plan, output, self.keep.get())

    def finished(self, result):
        self.reset()
        _, summary, notes, report = result
        self.label('03   /   REPORT', 10, self.panel)
        self.label(summary, 12, self.panel)
        self.label(f'Saved as {report.name}', 10, self.panel)
        text = ScrolledText(self.panel, height=6, width=68, relief='flat', bg=PAPER, wrap='word')
        text.insert('end', '\n'.join(notes[:200]) or 'No issues found.')
        text.configure(state='disabled')
        text.pack(fill='both', expand=True)
        self.status['text'] = 'The text report includes all skipped entries and reasons.'
        self.button('New export', self.home)
        self.button('Get it on your phone', phone, True)

    def start(self, operation, *args):
        self.busy = True
        self.stop.clear()
        self.status['text'] = 'Reading export…' if operation is scan else 'Preparing output…'
        for control in self.controls:
            control.configure(state='disabled')
        self.cancel = self.button('Cancel', self.stop.set)
        self.bar.configure(value=0, mode='indeterminate')
        self.bar.start()

        def work():
            try:
                result = operation(*args, progress=lambda *p: self.events.put(('progress', p)),
                                   stop=self.stop.is_set)
                self.events.put(('scan' if operation is scan else 'done', result))
            except Cancelled:
                self.events.put(('cancel', None))
            except Exception as error:
                self.events.put(('error', friendly(error)))

        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        latest = None
        while not self.events.empty():
            event, result = self.events.get()
            if event == 'progress':
                latest = result
                continue
            if self.closing:
                self.root.destroy()
                return
            latest = None
            self.busy = False
            self.bar.stop()
            self.bar.configure(mode='determinate', value=0)
            self.controls.remove(self.cancel)
            self.cancel.destroy()
            for control in self.controls:
                control.configure(state='normal')
            if event == 'scan':
                self.review(result)
            elif event == 'done':
                self.finished(result)
            elif event == 'error':
                self.status['text'] = 'Check the files and try again.'
                messagebox.showerror('Could not finish', result)
            else:
                self.home()
        if latest:
            phase, count, total = latest
            self.bar.stop()
            self.bar.configure(mode='determinate', maximum=total, value=count)
            self.status['text'] = f'{phase}    {count:,} / {total:,}'
        self.root.after(60, self.poll)

    def close(self):
        if self.busy:
            self.closing = True
            self.stop.set()
        else:
            self.root.destroy()


if __name__ == '__main__':
    window = TkinterDnD.Tk()
    App(window)
    window.mainloop()
