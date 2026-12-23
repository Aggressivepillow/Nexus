"""Text of the public GitHub release: what is new, and what a visitor must know before running the installer. Writes Markdown to the given file."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def notes():
    from sc_copilot.release import VERSION
    from sc_copilot.whats_new import NOTES
    news='\n'.join('- '+line for line in NOTES.get(VERSION,())) or '- Small fixes.'
    return f'''Nexus is an unofficial, free fan project for Star Citizen. It is not endorsed or supported by Roberts Space Industries or Cloud Imperium Games.

**New in {VERSION}**

{news}

**Installing**

Nexus 0.9.25 and newer offer this version themselves. For a first installation, download `Nexus-Setup-{VERSION}.exe`. Its first page says what Nexus does, its limits and how it uses your data. Windows 10 or 11, 64-bit.

This is preview software, and the installer is not signed with a certificate, so Windows may warn about it. `SHA256SUMS.txt` lists its checksum; compare it with `Get-FileHash` in PowerShell.
'''


if __name__=='__main__':
    Path(sys.argv[1]).write_text(notes(),encoding='utf-8')
