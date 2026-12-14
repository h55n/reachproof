import asyncio, sys
sys.path.insert(0, "/downloads/reachproof")
from selfgraph import SelfGraph
import bridge, reach, graphstore

async def main(db: str, app_root: str):
    async with graphstore.open_graph(db) as g:
        gr = await reach.Graph.load(g)
        f = bridge.facts(app_root, gr.nodes)
        print("edges", len(f["relations"]), "notes", f["notes"][:5])
        if f["relations"]:
            await g.insert.facts({"entities": [], "relations": f["relations"]})
        print("inserted")

asyncio.run(main(sys.argv[1], sys.argv[2]))
