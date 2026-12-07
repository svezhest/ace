"""The graph of harness versions: measure a node, find what fails, fix it on branches, merge the branches, repeat.

A node is a commit of src/ in the graph's own git repository, with the logs of its runs once it is measured.
A cycle starts at the head of develop:
- expand a node: drafters read failed runs and record what went wrong; the filtrator turns a finding into a ticket;
  a chain of writers fixes the ticket on its branch until the evaluator accepts — the accepted change is a child node;
- nodes are expanded one by one until the cycle has LEAVES_PER_MERGE leaves or none of them can be expanded, then the
  leaves are merged into develop; a cycle whose root gets no accepted change ends the graph;
- the merged develop is measured and starts the next cycle.

    python3 -m nrhsi.graph appworld --out runs/NAME      state: runs/NAME/graph.json, restart continues from it"""
