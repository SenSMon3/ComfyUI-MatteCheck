# MatteCheck

Find changes outside an inpainting mask.

[![The planet is allowed. The star and the two gondola panels are flagged.](docs/review.png)](https://sensmon3.github.io/ComfyUI-MatteCheck/)

[Try the comparison](https://sensmon3.github.io/ComfyUI-MatteCheck/) or save the [offline version](docs/index.html).

The [test scene](examples/plates.html) uses a shared sky, a gondola and one permitted edit.
Only the sun can change. The clean candidate adds a ringed planet. The other one also changes the gondola and adds a star.

## In ComfyUI

Clone this repository into your ComfyUI custom node directory. Install the requirements with the same Python interpreter that runs ComfyUI. Restart the server and look under **image / MatteCheck**.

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

## What gets counted

The default threshold is four 8-bit levels in the worst RGB channel. A change must exceed it to count. The optional [Oklab](https://bottosson.github.io/posts/oklab/) setting uses Euclidean distance times 100, assuming sRGB input. The same number means different things in those two modes.

A mask value of 0.5 or more allows an edit by default. Set a guard width to ignore a square dilation ring around that area. The leak percentage uses only the remaining protected pixels as its denominator. At least 1% of the editable area must change, so passing through the input alone fails.

The inspector processes one candidate at a time in stripes with overlapping mask context. It keeps a Boolean spill map per candidate. Region grouping runs on the CPU. Boxes use exclusive right and bottom coordinates. Regions use eight neighbors. The report lists the largest eight. Above 50,000 scanline runs, region counts become null and a configured region limit fails closed. Pixel counts remain available.

## Check files without starting a server

Install PyTorch, NumPy and Pillow. Run the command from the repository root with a fresh output folder.

~~~sh
python -m mattecheck examples/original.png examples/mask.png examples/spill.png examples/original.png examples/clean.png --pick --output check.local
~~~

The printed JSON describes all candidates. With `--pick`, success means at least one passed and `index.txt` contains the selected index. Without it, every candidate must pass. Exit 1 means rejection and 2 means an input error. A mask leak says nothing about whether an edit looks good.
