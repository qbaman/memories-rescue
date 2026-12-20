from datetime import date
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from tkinterdnd2 import TkinterDnD, DND_FILES

from options import CAPTIONS, MEDIA, Options, select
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
        root.minsize(740, 660)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.busy = self.closing = False
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.plan = None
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
        self.fields = {}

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
        info = plan.summary()
        for row in (info[:3], info[3:6], info[6:]):
            self.label('     ·     '.join(f'{name}  {value}' for name, value in row), 10, self.panel)
        if any(not m.source for m in plan.items) or plan.incomplete:
            self.label('Check for missing ZIP parts. Start over with every part or restore available files.', 10, self.panel)
        if plan.warnings:
            self.label(' '.join(dict.fromkeys(plan.warnings))[:130], 9, self.panel)

        dates = [m.date.date() for m in plan.items if m.date]
        self.bounds = (min(dates), max(dates)) if dates else (None, None)
        years = sorted({str(day.year) for day in dates}, reverse=True)
        grid = tk.Frame(self.panel, bg='white')
        grid.pack(fill='x', pady=6)
        self.fields = {}
        for i, (name, choices, value) in enumerate([
                ('Photo captions', CAPTIONS, CAPTIONS[0]), ('Media type', MEDIA, MEDIA[0]),
                ('Date range · UTC', ['All time', *years], 'All time'),
                ('From · YYYY-MM-DD', None, self.bounds[0]), ('To · YYYY-MM-DD', None, self.bounds[1])]):
            row, col = divmod(i, 3)
            tk.Label(grid, text=name, bg='white', fg=INK).grid(row=row*2, column=col, sticky='w')
            grid.columnconfigure(col, weight=1)
            var = self.fields[name] = tk.StringVar(value=str(value or ''))
            if choices:
                field = ttk.Combobox(grid, textvariable=var, values=choices, width=19, state='readonly')
                if i == 2:
                    field.bind('<<ComboboxSelected>>', self.choose_year)
            else:
                field = ttk.Entry(grid, textvariable=var, width=15)
                field.bind('<FocusOut>', self.clamp_dates)
            if i >= 2 and not dates:
                field.configure(state='disabled')
            field.grid(row=row*2+1, column=col, padx=(0, 10), pady=(0, 4), sticky='ew')
        self.label('Video captions can’t be merged yet. Photos include GPS where available.', 9, self.panel)
        toggles = tk.Frame(self.panel, bg='white')
        toggles.pack(fill='x')
        for name in ('Keep duplicates', 'Include undated items'):
            var = self.fields[name] = tk.BooleanVar()
            tk.Checkbutton(toggles, text=name, variable=var, bg='white', fg=INK).pack(side='left')
        self.button('Start over', self.home)
        self.restore_button = self.button('Choose output…', self.confirm, True)
        for name, var in self.fields.items():
            if name != 'Date range · UTC':
                var.trace_add('write', self.preview)
        self.preview()

    def choose_year(self, event):
        year = event.widget.get()
        first, last = self.bounds
        if year != 'All time':
            first = max(first, date(int(year), 1, 1))
            last = min(last, date(int(year), 12, 31))
        self.fields['From · YYYY-MM-DD'].set(first)
        self.fields['To · YYYY-MM-DD'].set(last)
        self.fields['Date range · UTC'].set(year)

    def clamp_dates(self, event=None):
        if self.bounds[0]:
            for name in ('From · YYYY-MM-DD', 'To · YYYY-MM-DD'):
                try:
                    value = date.fromisoformat(self.fields[name].get())
                except ValueError:
                    continue
                value = min(max(value, self.bounds[0]), self.bounds[1])
                if str(value) != self.fields[name].get():
                    self.fields[name].set(value)

    def preview(self, *args):
        if self.busy:
            return
        f = {key: var.get() for key, var in self.fields.items()}
        self.restore_button.configure(state='disabled')
        start, end = self.bounds
        if start:
            try:
                start = date.fromisoformat(f['From · YYYY-MM-DD'])
                end = date.fromisoformat(f['To · YYYY-MM-DD'])
            except ValueError:
                self.status['text'] = 'Enter both dates as YYYY-MM-DD.'
                return
            preset = 'All time' if (start, end) == self.bounds else 'Custom'
            if start == max(self.bounds[0], date(start.year, 1, 1)) and end == min(
                    self.bounds[1], date(start.year, 12, 31)) and preset != 'All time':
                preset = str(start.year)
            self.fields['Date range · UTC'].set(preset)
            if not self.bounds[0] <= start <= end <= self.bounds[1]:
                self.status['text'] = 'Choose dates within the export. From must be on or before To.'
                return
        self.options = Options(f['Photo captions'], f['Media type'], start, end,
                               f['Keep duplicates'], f['Include undated items'])
        _, c = select(self.plan, self.options)
        photos = 'photo' if c['photos'] == 1 else 'photos'
        videos = 'video' if c['videos'] == 1 else 'videos'
        clean = f" ({c['clean']} extra clean)" if c['clean'] else ''
        self.status['text'] = (
            f"{c['photos']} {photos}{clean} · {c['videos']} {videos} · about {c['bytes']:,} bytes\n"
            f"Excluded by type {c['media']} · dates {c['date']} · undated {c['undated']} · "
            f"duplicates {c['duplicates']} · missing {c['missing']}")
        if c['photos'] + c['videos']:
            self.restore_button.configure(state='normal')

    def confirm(self):
        self.clamp_dates()
        if self.restore_button['state'] == 'disabled':
            return
        output = filedialog.askdirectory(title='Choose a local output folder')
        if output and messagebox.askokcancel('Restore Memories', f'Write selected copies and a report to\n{output}?'):
            self.start(process, self.plan, output, self.options)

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
        if operation is process:
            self.reset()
            self.label('Restoring your selection…', 15, self.panel)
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
                if self.plan:
                    self.review(self.plan)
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
