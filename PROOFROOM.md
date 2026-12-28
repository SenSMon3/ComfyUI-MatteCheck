# Proofroom

[中文](PROOFROOM.zh-CN.md) · [ComfyUI setup](COMFYUI.md) · [Sample review](proofroom/guide/sample.html)

The client liked the first and third shots. They want a plain background on the second one. Proofroom keeps the two approvals, sends just the replacement for review and packs the three approved files together.

![A local order for three product shots](proofroom/guide/studio-en.png)

## Try an order

Use Python 3.13 in a fresh virtual environment. Run these commands from the repository root on the `proofroom` branch.

```sh
python -m pip install -r requirements-proofroom.txt
python -m proofroom --open
```

Open the [local desk](http://127.0.0.1:18741/?lang=en) and click **Sample order**. One transparent cutout produces three 1200 × 1200 shots. You can run the whole order on one computer.

1. **Export review** downloads an HTML file. Open it in a browser. Approve shots one and three. Click the background in shot two, request a change and leave a note. Enter your name and download the JSON before closing the page.
2. Import the JSON at the desk. Pick another backdrop for shot two, or download the plate and mask and upload your own edit. Keep the original canvas size and flatten the output. The next review contains only shot two.
3. Approve the replacement and import the reply. Download the ZIP and check the filenames. The versions should be **1, 2, 1**.
4. Extract the ZIP. Open `receipt.html` and select all three PNGs. The browser checks filenames, byte counts and SHA-256 digests. Download the receipt and import it at the desk to mark the order received.

For a client handoff, send the review HTML and the delivery ZIP through your usual file channel. Ask for a JSON reply at each step. The files work offline. Recipients type their own names. A receipt records a file check and a name, without authenticating the person.

## What the pixel check catches

**Compare** shows the laid-out plate and the proposed edit. On the **Mask** tab, black protects the product and white allows changes. A difference greater than four levels in any RGB channel counts as an edit. One changed pixel in the protected area blocks review. At least 1% of the editable area must change.

Check the logo and composition yourself. The test compares the edit with the laid-out plate, so it can't catch a mistake already present on that plate.

## Using your own photos

Choose **New project** and select 1–50 PNG, JPEG or WebP files. Each file can be up to 20 MiB, 16 megapixels and 8192 pixels on the long side. The desk limits each upload batch to 127 MiB. File stems become product codes, with a suffix for duplicates.

Transparent cutouts keep their silhouette. An ordinary photo gets a frame. The built-in studio uses three fixed backdrops. Choose the same one twice and you'll get the same picture. A [local ComfyUI graph](COMFYUI.md) can replace the background. The bundled graph uses a solid color and needs no model weights.

If you set a unit cost, the estimate counts every version that produced an image, including rejected edits. Check your provider's invoice for actual charges.

## Local storage

SQLite keeps images and version history under `~/Proofroom-data` by default. Pass `--data PATH` to use a different folder. Stop the app before copying the folder for a backup. Archiving keeps the images on disk.

The server listens on loopback. Keep it off the public internet. Review files include the brief, client name and previews. Recalling a round prevents replies from changing the order. Copies you've sent can still be read.

## Checks

```sh
python -m unittest discover -s tests_proofroom -v
```

[The three-shot regression test](tests_proofroom/test_flow.py) checks stale feedback, duplicate imports, recovery after a restart and the bytes in the final ZIP. The [browser test](tests_proofroom/browser.py) runs the handoff in an isolated temporary workspace. For that test, install Node.js and Chromium as well.

```sh
npm install --no-save --package-lock=false --ignore-scripts playwright-core@1.66.1
npx playwright-core install chromium
python -m tests_proofroom.browser
```

Set `PROOFROOM_BROWSER` to a local Chrome executable to skip the browser download.

The ORBE cutout was generated for these examples. All review actions shown here come from test orders. See [NOTICE](proofroom/NOTICE) and the [PolyForm Noncommercial license](proofroom/LICENSE.md) for the Proofroom code.
