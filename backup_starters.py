"""Back up approved starter source paths without touching the submodule's checkout or index."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REMOTE = "git@github.com:stefan-c-kremer/webject-image.git"
BRANCH = "refs/heads/starter-backups"
STARTER = re.compile(r"(?:bootstrap|(?:boot|academic)-[0-9]{3})")
ASSET = re.compile(r"(?:image\.json|index\.html|desktop\.js|style\.css|methods/[a-zA-Z0-9._]+\.py)")
SENSITIVE = re.compile(
    r"-----BEGIN [^-]*PRIVATE KEY-----|github_pat_|gh[pousr]_[A-Za-z0-9]{25,}|"
    r"AKIA[A-Z0-9]{16}|(?:password|api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"]{6,}['\"]|"
    r"\b[a-z]+://[^\s/:]+:[^\s/@]+@|/Users/|/home/|/srv/webjects/",re.I)
ROOTS = {"application","classes","desktop","format_version","system","browser"}


def fields(node):
    values={f["key"]:f.get("value") for f in node["fields"]}
    if len(values)!=len(node["fields"]):
        raise ValueError("Duplicate image fields")
    return values


def validate_image(raw, files, original):
    graph=json.loads(raw)
    if graph.keys()!={"nodes","format","pyrsisto_commit"} or graph["format"]!="webjects-image-1":
        raise ValueError("Unexpected image format")
    nodes=graph["nodes"]
    root=fields(nodes["root"])
    if root.keys()!=ROOTS:
        raise ValueError("Expected an unclaimed starter without account or course data")
    refs={"image.json"}
    for node in nodes.values():
        values=fields(node)
        if any(k.casefold() in {"security","password","credentials","sessions","verifier","roster","submissions","drafts","privatekey"} for k in values):
            raise ValueError("Potential private fields")
        refs.update(f["file"] for f in node["fields"] if "file" in f)
    if refs!=files:
        raise ValueError("File references differ from reviewed starter paths")
    def workspace(data):
        graph_nodes=data["nodes"]
        def child(node,key):
            return graph_nodes[fields(node)[key]["ref"]]
        base=graph_nodes["root"]
        desk=child(child(base,"desktop"),"workspace")
        return (fields(child(desk,"editor"))["value"],fields(child(desk,"output"))["value"])
    if workspace(graph)!=workspace(json.loads(original)):
        raise ValueError("Editor or transcript differs from the reviewed starter")


def snapshot(root, remote=REMOTE, *, publish=False):
    images=root/"images"
    if images.is_symlink() or not (images/".git").exists():
        raise ValueError("Expected an initialized images submodule")
    env=os.environ.copy()
    for key in ("GIT_DIR","GIT_WORK_TREE","GIT_INDEX_FILE","GIT_COMMON_DIR"):
        env.pop(key,None)
    env.update(GIT_TERMINAL_PROMPT="0",GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=15")
    def git(*args,data=None):
        return subprocess.run(["git",*args],cwd=images,env=env,input=data or b"",
            stdout=subprocess.PIPE,check=True,timeout=120).stdout
    refs={ref:oid for oid,ref in (line.split() for line in
        git("ls-remote",remote,"refs/heads/main",BRANCH).decode().splitlines())}
    main,previous=refs["refs/heads/main"],refs[BRANCH]
    git("fetch","--no-write-fetch-head","--no-tags","--no-recurse-submodules",remote,main,previous)
    if git("rev-parse","HEAD").decode().strip()!=main:
        raise ValueError("Starter checkout differs from GitHub main. Review the pinned version before taking snapshots.")
    expected={}
    for row in git("ls-tree","-r",main).decode().splitlines():
        attr,filename=row.split("\t",1)
        folder,sep,asset=filename.partition("/")
        if not sep or not STARTER.fullmatch(folder):
            continue
        mode,kind,oid=attr.split()
        if mode!="100644" or kind!="blob" or not ASSET.fullmatch(asset):
            raise ValueError("Review newly introduced starter file types")
        expected.setdefault(folder,{})[asset]=oid
    catalogue=json.loads((root/"catalogue.json").read_bytes())["images"]
    if not expected or {"images/"+s for s in expected}!={e["source"] for e in catalogue}:
        raise ValueError("The catalogue and approved starter directories differ. Review new starters before publishing.")
    updates=[]
    captured={}
    for folder,assets in sorted(expected.items()):
        source=images/folder
        if source.is_symlink() or not source.is_dir():
            raise ValueError("Missing starter or symbolic link")
        found=set()
        for path in source.rglob("*"):
            if path.is_symlink():
                raise ValueError("Starter contains a symbolic link")
            if path.is_dir() or path.name==".DS_Store":
                continue
            asset=path.relative_to(source).as_posix()
            if asset not in assets or not path.is_file() or path.stat().st_size>2_000_000:
                raise ValueError("Unexpected file in "+folder+". Review before publishing.")
            found.add(asset)
            raw=path.read_bytes()
            if b"\0" in raw or SENSITIVE.search(raw.decode("utf8")):
                raise ValueError("Review potential sensitive content in "+folder+"/"+asset)
            captured[path]=raw
            oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
            if oid!=assets[asset]:
                updates.append((folder+"/"+asset,raw))
        if found!=assets.keys():
            raise ValueError("Missing starter files in "+folder)
        validate_image(captured[source/"image.json"],found,git("show",main+":"+folder+"/image.json"))
    if any(p.read_bytes()!=raw for p,raw in captured.items()):
        raise ValueError("Starter sources changed during capture. Retry.")
    with tempfile.TemporaryDirectory() as tmp:
        env["GIT_INDEX_FILE"]=str(Path(tmp)/"index")
        git("read-tree",main)
        for filename,raw in updates:
            oid=git("hash-object","-w","--stdin",data=raw).decode().strip()
            git("update-index","--cacheinfo","100644",oid,filename)
        tree=git("write-tree").decode().strip()
        print(f"Checked {len(expected)} starters and {len(captured)} files.")
        if git("rev-parse",previous+"^{tree}").decode().strip()==tree:
            print("Already backed up at",previous)
            return previous
        if not publish:
            print("A new starter snapshot is ready.")
            return None
        commit=git("commit-tree",tree,"-p",previous,"-m","Snapshot starter images from "+main[:12]).decode().strip()
        git("push","--no-recurse-submodules",remote,commit+":"+BRANCH)
        if git("ls-remote",remote,BRANCH).split()[0].decode()!=commit:
            raise ValueError("Could not confirm the remote backup")
        print("Verified backup",commit)
        return commit


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish",action="store_true",help="Push changed starter sources to the public backup branch")
    args=parser.parse_args()
    snapshot(Path(__file__).resolve().parent,publish=args.publish)
