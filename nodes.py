"""ComfyUI V3 wrappers for the standalone inspection functions."""

from comfy_api.latest import ComfyExtension, io

from .mattecheck import Policy, choose, inspect_batch
from .mattecheck.preview import lock, overlay


def sources():
    return [
        io.Image.Input(
            "original", tooltip="One reference image, or one per edit for inspection."
        ),
        io.Image.Input("edits", tooltip="Candidate images, in batch order."),
        io.Mask.Input("allowed", tooltip="White is editable. Black is protected."),
    ]


def parameters():
    return [
        io.Combo.Input("metric", options=["rgb", "oklab"], default="rgb"),
        io.Float.Input(
            "threshold",
            default=4.0,
            min=0.0,
            max=255.0,
            step=0.1,
            tooltip="Maximum RGB channel delta in byte levels, or Oklab distance times 100.",
        ),
        io.Float.Input("cutoff", default=0.5, min=0.001, max=1.0, step=0.01),
        io.Int.Input(
            "guard",
            default=0,
            min=0,
            max=128,
            tooltip="Ignore a ring of this many pixels outside the edit region.",
        ),
        io.Float.Input("allowed_percent", default=0.0, min=0.0, max=100.0, step=0.01),
        io.Float.Input("required_percent", default=1.0, min=0.0, max=100.0, step=0.01),
        io.Int.Input(
            "max_blob",
            default=-1,
            min=-1,
            max=2147483647,
            tooltip="Largest allowed spill region in pixels. Use -1 to disable.",
        ),
    ]


def settings(kwargs):
    kwargs = dict(kwargs)
    if kwargs.get("max_blob") == -1:
        kwargs["max_blob"] = None
    return Policy(**kwargs)


class Inspect(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MatteCheckInspect",
            display_name="MatteCheck · Inspect",
            category="image/MatteCheck",
            inputs=sources() + parameters(),
            outputs=[
                io.Image.Output(display_name="overlay"),
                io.Mask.Output(display_name="leaks"),
                io.Boolean.Output(display_name="all_pass"),
                io.String.Output(display_name="report"),
            ],
        )

    @classmethod
    def execute(cls, original, edits, allowed, **kwargs):
        result = inspect_batch(original, edits, allowed, settings(kwargs))
        return io.NodeOutput(
            overlay(edits, result.spill), result.spill.float(), result.passed, result.json()
        )


class Pick(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MatteCheckPick",
            display_name="MatteCheck · Pick",
            category="image/MatteCheck",
            inputs=sources() + parameters(),
            outputs=[
                io.Image.Output(display_name="selected"),
                io.Int.Output(display_name="index"),
                io.String.Output(display_name="report"),
            ],
        )

    @classmethod
    def execute(cls, original, edits, allowed, **kwargs):
        frame, index, result = choose(original, edits, allowed, settings(kwargs))
        return io.NodeOutput(frame, index, result.json())


class Protect(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MatteCheckProtect",
            display_name="MatteCheck · Protect",
            category="image/MatteCheck",
            inputs=sources()
            + [
                io.Float.Input("cutoff", default=0.5, min=0.001, max=1.0, step=0.01),
                io.Boolean.Input(
                    "feather",
                    default=False,
                    tooltip="Blend by mask strength inside the allowed region.",
                ),
            ],
            outputs=[io.Image.Output(display_name="protected")],
        )

    @classmethod
    def execute(cls, original, edits, allowed, cutoff=0.5, feather=False):
        return io.NodeOutput(lock(original, edits, allowed, cutoff=cutoff, feather=feather))


class Extension(ComfyExtension):
    async def get_node_list(self):
        return [
            Inspect,
            Pick,
            Protect,
        ]
