when picking a filter, clear the search bar

in the lightbox, use the thumbnail as a placeholder to wait for the full resolution to load

optimize the full images with pngquant or similar, plus cap the resolution at 800 px. don't keep the originals, replace them

Create an ingestion command line tool, that does the following for each audio track in a given folder:
- ask for the starting index (if not provided) 
- add entry to kaibox.json
    - sequential index
    - title and artist from track's filename (format: "{title} - {artist}.mp3")
    - path to cover image
    - tags: if there's metadata with that info on the file, otherwise an empty array
- extract cover image if there is one
    - optimize (pngquant), cap resolution at 800px and create thumbnails (160px)
- rename the audio files with the 3-number zero-padded index as a prefix`
- remove the silence at the beginning, if there is one with something like
- remove metadata (eg. cover image, title, tags, etc...) from the audio file
ffmpeg -i input.mp3 -af silenceremove=start_periods=1:start_duration=0.5:start_threshold=-50dB output.mp3
