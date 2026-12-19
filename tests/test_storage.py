import stat

from core_v1.storage import remove_tree


def test_remove_tree_handles_read_only_files(tmp_path):
    tree = tmp_path / "generated-tree"
    nested = tree / ".git" / "objects" / "aa"
    nested.mkdir(parents=True)
    read_only = nested / "object"
    read_only.write_text("synthetic", encoding="utf-8")
    read_only.chmod(stat.S_IREAD)

    remove_tree(tree)

    assert not tree.exists()
