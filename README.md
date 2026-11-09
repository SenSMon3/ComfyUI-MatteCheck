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
