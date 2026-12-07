import argparse

from nrhsi import bench
from nrhsi.graph import __doc__ as description
from nrhsi.graph.graph import Graph


def main():
    parser = argparse.ArgumentParser(prog="python3 -m nrhsi.graph", description=description,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bench", choices=bench.names())
    parser.add_argument("--out", required=True, help="the folder of the graph; its name is the name of the graph")
    parser.add_argument("--tasks", type=int, default=40, help="tasks in one measurement")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--cycles", type=int, default=99, help="cycles to go through")
    parser.add_argument("--workers", type=int, default=2, help="tasks measured at the same time")
    parser.add_argument("--stand", required=True, help="the stand profile, stands/NAME.json: the model of the harness and of every role")
    parser.add_argument("--harness", help="the folder of the harness a new graph starts from, e.g. src/ of a node of "
                                          "another graph; without it, the starting harness of the benchmark")
    options = parser.parse_args()
    if options.harness and not bench.Bench(options.bench).is_bench_of(options.harness):
        parser.error(f"{options.harness} is not a harness of {options.bench}: its bridge.py is not the benchmark's")
    Graph(options).run()


if __name__ == "__main__":
    main()
