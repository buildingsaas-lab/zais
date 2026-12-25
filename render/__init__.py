"""Render: an approved script with its voiceover becomes an MP4.

`writer.py` and its writers (Claude Code, or a chat model) write each scene's HyperFrames file;
`composition.py` lays out the video from those scenes and their clips; `templates/` holds Zais's
own frame (the video, captions, wipes and the title card); `hyperframes_backend.py` checks and
renders the project; `checks.py` is the render critic's file checks.
"""
