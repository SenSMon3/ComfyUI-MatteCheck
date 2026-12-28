# Rendering a Proofroom order in ComfyUI

The Studio renderer works on its own. Choose ComfyUI when you have a local graph that should run on each product. The browser sends a brief and the source files to Proofroom. Only the operator can configure the graph.

## Try the connection without a checkpoint

1. Start a trusted local ComfyUI instance on `127.0.0.1:8188`. The [five-node example](proofroom/workflow.example.json) uses only core nodes. An offline CPU instance is enough.
2. From the Proofroom source directory, start the app in PowerShell.

```powershell
$env:PROOFROOM_COMFY_WORKFLOW = (Resolve-Path .\proofroom\workflow.example.json).Path
$env:PROOFROOM_COMFY_PORT = "8188"
python -m proofroom
```

3. Open [Proofroom](http://127.0.0.1:18741/), create an order with a transparent product cutout and choose ComfyUI. The sample fills the editable background with sand and keeps the product. It uses no prompt or model. Check the product edge before sending the review file.

The ComfyUI option checks the local configuration. It does not start the server or probe the port. Set the port only if your ComfyUI instance uses a different one. To disable the connector, unset `PROOFROOM_COMFY_WORKFLOW` and restart Proofroom.

## Connect a local inpainting graph

Export your workflow in **API format**, keep a private copy outside the repository and edit the following input values in that copy. Replace each entire value with the quoted string. A prompt cannot supply a node, a file path or a server address.

| Node | Input | JSON value |
| --- | --- | --- |
| LoadImage | image | `"$reference"` |
| LoadImageMask | image | `"$mask"` |
| LoadImageMask | channel | `"red"` |
| CLIPTextEncode | text | `"$prompt"` |
| Optional canvas inputs | width, height | `"$width"`, `"$height"` |

White pixels permit edits. Black pixels protect the product. For a diffusion workflow, composite the generated background over the original with `ImageCompositeMasked` before the final output. This prevents a VAE round trip from changing pixels on the product. Use exactly one output, either `PreviewImage` or `SaveImage`. It must return a single PNG at the input size.

Point the environment variable at this copy and restart Proofroom. Pin the file for the duration of an order. The worker reads it for each image. The [connector](proofroom/comfy.py) accepts a small list of local node types. Checkpoint names and sampler settings come from your file. Run the graph directly in ComfyUI first to check model availability and memory use.

## Where the files go

Proofroom uploads two metadata-free PNGs to the local ComfyUI input folder under random names. ComfyUI can retain those files, prompts, history and generated images. Use an isolated workspace for client material and apply your normal retention policy there as well.

The connector uses a direct loopback HTTP connection and does not follow redirects. The workflow file is limited to 512 KiB and 256 nodes. Each image is limited to 32 MiB and 16,777,216 pixels. The client has a 120-second job deadline. On a timeout, check the ComfyUI queue before starting another version. An accepted job can still finish after the client stops waiting.

## Reproduce the connector checks

```sh
python -m unittest discover -s tests_proofroom -p test_comfy.py -v
```

These tests serve fixture responses on a temporary loopback port. They cover upload binding, prompt substitution, history polling, image dimensions, rejected node types, redirects and failure handling.

In a separate CPU check with ComfyUI 0.50.0, the example graph changed 36,864 editable pixels in a synthetic 256 × 192 plate. All 12,288 protected pixels matched the source. The sand fill differed from the configured color by one 8-bit level per channel. This checks the file exchange and mask orientation. A diffusion model was not involved.
