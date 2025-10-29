import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import torch

pytest.importorskip("comfy_api.latest")


@pytest.fixture(scope="module")
def registry():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "mattecheck_extension", root / "__init__.py", submodule_search_locations=[str(root)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    async def load():
        extension = await module.comfy_entrypoint()
        return await extension.get_node_list()

    nodes = asyncio.run(load())
    return {node.define_schema().node_id: node for node in nodes}


def test_three_nodes(registry):
    assert set(registry) == {"MatteCheckInspect", "MatteCheckPick", "MatteCheckProtect"}


def test_outputs(registry):
    a = torch.zeros(1, 12, 16, 3)
    b = torch.ones(2, 12, 16, 3)
    m = torch.zeros(12, 16)
    m[:4] = 1
    b[1, 4:] = 0
    view, spill, okay, report = (
        registry["MatteCheckInspect"].execute(a, b, m, max_blob=-1).result
    )
    assert not okay and view.shape == b.shape and spill.dtype == torch.float32
    assert json.loads(report)["items"][0]["leaked"] == 8 * 16
    selected, index, _ = registry["MatteCheckPick"].execute(a, b, m).result
    assert index == 1
    (fixed,) = registry["MatteCheckProtect"].execute(a, b[:1], m).result
    assert torch.equal(selected, fixed)


def test_no_silent_resize(registry):
    a = torch.zeros(1, 8, 8, 3)
    with pytest.raises(ValueError, match="dimensions"):
        registry["MatteCheckInspect"].execute(a, a, torch.ones(1, 64, 64))
    with pytest.raises(ValueError, match="No edit passed"):
        registry["MatteCheckPick"].execute(a, a, torch.ones(1, 8, 8))
