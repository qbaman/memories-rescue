from tkinter import messagebox


def help_export():
    messagebox.showinfo('Request your Memories',
        'In Snapchat, open Settings → Privacy Controls → My Data.\n\n'
        'Turn on Export your Memories and choose Request Only Memories. '
        'Choose All Time, include JSON if offered, then submit the request.\n\n'
        'The download link expires. Download every ZIP part before it does. '
        'Select all parts together here, including the files with the actual photos and videos. '
        'A history file alone cannot restore missing media.')


def phone():
    messagebox.showinfo('Get it on your phone',
        'iPhone\n\nCopy the dated folders to Files, open a month, select the photos and videos, '
        'then use Share → Save to Photos (or Save Images / Save Videos). '
        'From a Mac you can also AirDrop the media. If you use iCloud Photos, '
        'you can import the files there yourself and let them sync.\n\n'
        'Android\n\nConnect by USB, unlock the phone and select File transfer. '
        'Copy the year folders into Pictures or DCIM. Allow a little time for the gallery to refresh.\n\n'
        'Transfer the original output files to keep the dates. Check a small batch first '
        'and sort by date taken. Some apps show date added or convert UTC times to local time.')
