# Proofroom

[中文说明](PROOFROOM.zh-CN.md) · [Operator guide](PROOFROOM.md) · [ComfyUI nodes](MATTECHECK.md)

A local desk for product photographers and retouchers. Send the client one HTML file, take back their notes, and put only the approved versions in the delivery ZIP.

[![Three versions of an ORBE flask at the review desk](proofroom/guide/studio-en.png)](PROOFROOM.md)

## Try the client side

[Save the sample review](proofroom/guide/sample.html) with GitHub’s **Download raw file** button. Open it in a browser. Click the background of the second shot, leave a note and approve the other two. The page works offline. It can switch between English and Chinese.

That sample belongs to a finished test order. To import a reply, export a fresh review from your own desk.

## Run the desk

Use Python 3.13 in a virtual environment. The built-in studio runs on the CPU.

```sh
git clone --branch proofroom --single-branch https://github.com/SenSMon3/ComfyUI-MatteCheck.git
cd ComfyUI-MatteCheck
python -m pip install -r requirements-proofroom.txt
python -m proofroom --open
```

Click **Sample order**. To try the whole handoff, [send one image back](PROOFROOM.md#try-an-order) and check the filenames when it comes back approved.

| Image | First review | Second review | File in the ZIP |
| --- | --- | --- | --- |
| ORBE-01 | Approved | | `01-ORBE-01-v01.png` |
| ORBE-02 | Change the background | Approved | `02-ORBE-02-v02.png` |
| ORBE-03 | Approved | | `03-ORBE-03-v01.png` |

The [ComfyUI connector](COMFYUI.md) is optional. Proofroom applies MatteCheck’s pixel rules to each edit using NumPy and Pillow. For the original mask inspector and PyTorch nodes, see [MatteCheck](MATTECHECK.md).

[Proofroom license](proofroom/LICENSE.md) · [Scope](proofroom/NOTICE) · [Reproduce the checks](PROOFROOM.md#checks)
