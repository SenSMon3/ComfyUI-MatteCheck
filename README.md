# MatteCheck

MatteCheck compares an inpainted image with its original and marks changed pixels outside the mask. Use it as a ComfyUI node or run the file comparison from Python.

[![The planet is allowed. The star and the two gondola panels are flagged.](docs/review.png)](https://sensmon3.github.io/ComfyUI-MatteCheck/)

[Try the comparison](https://sensmon3.github.io/ComfyUI-MatteCheck/) or save the [offline version](docs/index.html).

## Check a batch from the command line

Use a Python environment with PyTorch, NumPy and Pillow installed. Run from the repository root and choose a fresh output folder.

~~~sh
python -m mattecheck examples/original.png examples/mask.png examples/spill.png examples/original.png examples/clean.png --pick --output check.local
~~~

The command selects the third image, `clean.png`. Its zero-based index is `2` in `check.local/index.txt`. The [test scene](examples/plates.html) allows an edit inside the sun. The first candidate also changes 4,610 pixels outside the mask. The second leaves the whole image untouched.

The printed JSON describes all candidates. With `--pick`, success means at least one passed and `index.txt` contains the selected index. Without it, every candidate must pass. Exit 1 means rejection and 2 means an input error. The check measures where pixels changed. Review the selected image for visual quality.

## Install the ComfyUI nodes

Run the following commands from `ComfyUI/custom_nodes`. Install the requirements with the same Python interpreter that runs ComfyUI. Restart the server and look under **image / MatteCheck**.

~~~sh
git clone https://github.com/SenSMon3/ComfyUI-MatteCheck.git
cd ComfyUI-MatteCheck
python -m pip install -r requirements.txt
~~~

Connect the original image, a batch of candidates and a mask. White permits edits. Black protects the original. When loading a black and white PNG through Load Image (as Mask), select the red channel. Alpha has a different convention.

| Node | Result |
| --- | --- |
| Inspect | Tinted preview, binary leak mask, pass flag for the whole batch and JSON report |
| Pick | First passing image after ranking by spill count, peak error, mean error and input order. Returns its zero-based index and the full report. |
| Protect | Replace everything below the mask cutoff with original pixels. Feathering blends only inside the editable region. |

Pick requires one shared original and one shared mask. It raises an error if every candidate fails. Inspect and Protect accept a single reference or one per candidate. All sizes must match. Use floating-point RGB in the range 0 to 1.

## Mask and threshold settings

The default threshold is four 8-bit levels in the worst RGB channel. A change must exceed it to count. The optional [Oklab](https://bottosson.github.io/posts/oklab/) setting uses Euclidean distance times 100, assuming sRGB input. The same number means different things in those two modes.

A mask value of 0.5 or more allows an edit by default. Set a guard width to ignore a square dilation ring around that area. The leak percentage uses only the remaining protected pixels as its denominator. At least 1% of the editable area must change, so passing through the input alone fails.

The inspector processes one candidate at a time in stripes with overlapping mask context. It keeps a Boolean spill map per candidate. Region grouping runs on the CPU. Boxes use exclusive right and bottom coordinates. Regions use eight neighbors. The report lists the largest eight. Above 50,000 scanline runs, region counts become null and a configured region limit fails closed. Pixel counts remain available.

## Run the sample workflow in ComfyUI

Copy the four PNGs from [examples](examples) to `ComfyUI/input/mattecheck/`. Start ComfyUI, then run this from the project folder.

~~~sh
python examples/queue.py --port 8188
~~~

The script sends [an API prompt](examples/workflow_api.json) to localhost. It saves overlays, the winner and the repaired candidate under `output/mattecheck` and checks the reported counts. It requires no model. The fixture is drawn with Canvas. Use the shipped PNGs to reproduce the exact pixel counts across browsers.

Tested with [ComfyUI v0.50.0](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.50.0) and PyTorch 2.10 on CPU.

| Index | Candidate | Changed inside | Leaked outside | Decision |
| ---: | --- | ---: | ---: | --- |
| 0 | Extra star and repainted gondola | 22,012 | 4,610 | Reject |
| 1 | Original | 0 | 0 | Reject |
| 2 | Planet only | 22,012 | 0 | Pass |

The two panels account for 3,047 and 925 pixels. The star adds 638. In the CPU run both the selected PNG and the protected repair matched the clean plate pixel for pixel after decoding. See the [report](examples/report.json).

Run `python -m pytest -q` with pytest installed. The V3 adapter tests run when `comfy_api.latest` is importable. The standalone inspector has no server dependency.
