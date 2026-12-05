"""Read-only released model metadata. No asset binary transfers."""
import json
from urllib.error import HTTPError, URLError
from polyhaven import SLUGS, fetch_metadata, plan, CREDIT

def main():
    results=[]
    for slug in SLUGS:
        record={"slug":slug,"state":"metadata_error"}
        try:
            raw=fetch_metadata(slug)
            try:
                p=plan(slug,raw)
                record={"slug":slug,"state":"metadata_ready","plan":p}
            except (ValueError,KeyError,TypeError) as exc:
                variant=raw.get("gltf",{}).get("1k",{}).get("gltf",{})
                record.update(error=str(exc),available_formats=list(raw),gltf_resolutions=list(raw.get("gltf",{})),
                    main_url=variant.get("url"),include_paths=list(variant.get("include",{}) or {})[:40])
        except HTTPError as exc:
            record.update(error="HTTP "+str(exc.code))
            if exc.code in (401,403,429):
                results.append(record)
                break
        except (URLError,ValueError,KeyError,TypeError,TimeoutError) as exc:
            record.update(error=str(exc))
        results.append(record)
    print(json.dumps({"credit":CREDIT,"binary_downloads":0,"results":results},indent=2))
    return 0

if __name__=="__main__":raise SystemExit(main())
