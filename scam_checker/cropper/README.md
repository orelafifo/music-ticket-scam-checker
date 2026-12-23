# Crop box

An adjusted copy of [streamlit-cropper 0.3.1](https://github.com/turner-anderson/streamlit-cropper) by Turner Anderson,
used under its MIT licence (see `LICENSE`). Copied because the original has no setting for how the 8 points look, and
usability testers found them hard to see.

`frontend/` is the original's built JavaScript with these changes (in `static/js/main.fa84f96a.js`):

- the 8 points are solid black with a white outline, and bigger (16 pixels)
- the points show straight away, and stay after a click outside the box
- the picture shrinks to fit a phone screen, so no points are cut off

`__init__.py` is a shorter version of the original's Python code, keeping only what this app uses.
