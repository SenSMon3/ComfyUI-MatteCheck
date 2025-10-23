"""ComfyUI custom node entry point. The core has no server dependency."""


async def comfy_entrypoint():
    from .nodes import Extension

    return Extension()
