"""knlg 命令入口。

- `knlg gen-docs <sub> ...`      → 代码→文档(gendocs)
- `knlg index|query|stats|serve` → 检索(retrieval)

既支持 `python -m knlg ...`,也作为 console script `knlg`(见 pyproject)。
"""
import sys


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] == "gen-docs":
        from .gendocs.cli import main as gen_main
        return gen_main(argv[1:])
    from .retrieval.cli import main as ret_main
    return ret_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
