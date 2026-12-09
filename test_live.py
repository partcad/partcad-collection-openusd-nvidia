#
# partcad-openusd-nvidia, 2026
#
# Licensed under Apache License, Version 2.0.
#
"""The canary: the plugin against NVIDIA's own bucket.

test_nvidia_repo.py answers the bucket from a table laid out as NVIDIA's
bucket was when it was written. These ask the bucket itself, so that when NVIDIA
moves, renames or takes down what PartCAD draws - the trees of PartCAD's
example landscapes among it - this repository says so the night it happens,
rather than a picture somebody renders later.

They run only when asked: ``OPENUSD_LIVE=1 python -m pytest test_live.py -rs``,
which is what the 'Canary' workflow does every night. With usd-core installed,
a packed asset is opened as a stage as well.
"""

import base64
import importlib.util
import io
import os
import zipfile

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("OPENUSD_LIVE") != "1", reason="asks NVIDIA's bucket: set OPENUSD_LIVE=1"
)

_HERE = os.path.dirname(os.path.abspath(__file__))
_SPEC = importlib.util.spec_from_file_location("nvidia_repo_live", os.path.join(_HERE, "nvidia_repo.py"))
plugin = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(plugin)

# What PartCAD's landscape generator draws a tree as (des-landscape-gen's
# PROPS): this tree's trunk and limbs, a prim of their own - the whole of it
# in leaf is millions of triangles - and a small prop of another pack.
TREE = "Scarlet_Oak"
TRUNK = "/Root/Scarlet_Oak_trunk"
PROP = ("archvis-industrial", "Pallet_A1")


@pytest.fixture(scope="module")
def nvidia(tmp_path_factory):
    # Nothing kept from an earlier run: a kept listing would hide a change.
    os.environ["PARTCAD_OPENUSD_NVIDIA_CACHE"] = str(tmp_path_factory.mktemp("cache"))
    return plugin.Nvidia({"parameters": {}})


def _packed(nvidia, collection, name):
    parts = nvidia.get("%s/objects/part" % collection)
    assert name in parts, "%s is no longer in NVIDIA's %s: %s" % (name, collection, sorted(parts)[:20])
    path = parts[name]["path"].split("/")[-1]
    data = nvidia.get("%s/files/%s" % (collection, path))
    assert data, "%s of %s was not packed" % (name, collection)
    return zipfile.ZipFile(io.BytesIO(base64.b64decode(data)))


@pytest.mark.parametrize("collection, least", [("vegetation", 100), ("archvis-industrial", 50), ("simready", 500)])
def test_a_pack_is_listed_with_its_assets(nvidia, collection, least):
    parts = nvidia.get("%s/objects/part" % collection)
    assert len(parts) >= least, "NVIDIA's %s lists %d assets, where it listed more" % (collection, len(parts))
    assert all(config.get("type") == "usd" for config in parts.values())


def test_the_tree_partcad_draws_is_packed_with_its_look(nvidia):
    with _packed(nvidia, "vegetation", TREE) as z:
        names = z.namelist()
    assert names[0] == TREE + ".usd", names
    assert any(name.endswith(".mdl") for name in names), "no material came with it: %s" % names
    assert any(name.endswith((".png", ".jpg")) for name in names), "no image came with it: %s" % names


def test_a_prop_is_packed(nvidia):
    with _packed(nvidia, *PROP) as z:
        assert z.namelist()[0].endswith(PROP[1] + ".usd")


def test_the_tree_opens_as_a_stage_of_meshes(nvidia, tmp_path):
    Usd = pytest.importorskip("pxr.Usd")
    UsdGeom = pytest.importorskip("pxr.UsdGeom")
    with _packed(nvidia, "vegetation", TREE) as z:
        z.extractall(tmp_path)
    stage = Usd.Stage.Open(str(tmp_path / (TREE + ".usd")))
    meshes = [prim for prim in stage.Traverse() if prim.IsA(UsdGeom.Mesh)]
    assert meshes, "%s holds no mesh" % TREE
    box = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(stage.GetPseudoRoot())
    size = box.ComputeAlignedRange().GetSize()
    # Z up, in centimetres, and as tall as a tree: 12.8 m on 2026-12-09, as
    # usd-core bounds it. ('pc info' measured 12.2 m of what PartCAD builds of
    # it.)
    assert UsdGeom.GetStageUpAxis(stage) == "Z"
    assert 10.0 < size[2] * UsdGeom.GetStageMetersPerUnit(stage) < 15.0, size
    # The prim the landscapes draw, a mesh with its base at the origin: 8 757
    # triangles and 10 m tall on 2026-12-09, which the generator scales it by.
    trunk = stage.GetPrimAtPath(TRUNK)
    assert trunk and trunk.IsA(UsdGeom.Mesh), "%s has no mesh %s" % (TREE, TRUNK)
    counts = UsdGeom.Mesh(trunk).GetFaceVertexCountsAttr().Get()
    assert 1000 < sum(count - 2 for count in counts) < 50000
    box = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(trunk)
    low, high = box.ComputeAlignedRange().GetMin(), box.ComputeAlignedRange().GetMax()
    assert abs((low[0] + high[0]) / 2) < 100 and abs((low[1] + high[1]) / 2) < 100, (low, high)
    assert 8.0 < (high[2] - 0) * UsdGeom.GetStageMetersPerUnit(stage) < 12.0, (low, high)
