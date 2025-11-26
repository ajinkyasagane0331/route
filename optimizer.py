
# optimizer.py stub for demo
def optimize_with_ors(coords, start_index=0):
    # return geojson-less simple route (simulate ORS)
    return {"route": list(range(len(coords))), "geojson": None}

def optimize_offline(coords, start_index=0):
    return {"route": list(range(len(coords))), "ordered": coords}
