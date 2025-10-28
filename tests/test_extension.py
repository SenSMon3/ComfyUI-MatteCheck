import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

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
