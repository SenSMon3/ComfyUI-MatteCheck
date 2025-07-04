# MatteCheck

Find changes outside an inpainting mask.

Install NumPy and pytest, then run `python -m pytest` from the repository root.
Tensor tests also need PyTorch.

The [test scene](examples/plates.html) uses a shared sky, a gondola and one permitted edit.
Only the sun can change. The clean candidate adds a ringed planet. The other one also changes the gondola and adds a star.
