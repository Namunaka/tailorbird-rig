"""Resolve development progress and simulator evidence against each design page."""
from collections import defaultdict

from .config import confined, normalize_platforms, validate_alpha_entry
from .page_checks import revision_content, _file_digest
from .store import read


def implementation_report(project, revision):
    revisions=list(project.revisions)
    revisions=revisions[:revisions.index(revision)+1]
    _,manifest=project.revision(revision)
    pages=set(manifest['states'])
    devices={device['id'] for device in manifest['devices']}
    platforms=None
    raw_by_rev=[]
    for index,ident in enumerate(revisions):
        folder,rev_manifest=project.revision(ident)
        data=read(confined(folder,'implementation-evidence.json'),{})
        raw_by_rev.append((index,folder,data))
        if isinstance(data,dict) and data.get('platforms') is not None:
            try:
                platforms=normalize_platforms(data,manifest)
            except ValueError:
                pass

    content={}
    def digest(index,page,device):
        try:
            if index not in content:
                content[index]=revision_content(project,revisions[index])
            return content[index].test_digest(page,device)
        except (ValueError,KeyError,FileNotFoundError):
            return None

    if platforms is not None:
        return _multi_platform_report(revisions,raw_by_rev,pages,devices,platforms,digest)

    declarations=defaultdict(list)
    for index,folder,data in raw_by_rev:
        if not isinstance(data,dict):
            continue
        for page,entries in data.get('pages',{}).items():
            if page in pages:
                declarations[page].append((index,folder,entries,data.get('exclusions',{}).get(page,{})))

    report={'pages':{},'exclusions':{}}
    for page,history in declarations.items():
        index,folder,entries,exclusions=history[-1]
        passing={}
        for device in devices & entries.keys():
            start=len(revisions)-1
            current=digest(start,page,device)
            if current is None:
                continue
            while start>history[0][0] and digest(start-1,page,device)==current:
                start-=1
            if index<start:
                continue
            entry=entries[device]
            try:
                screenshot=validate_alpha_entry(folder,entry)
                previous=[(old_folder,old_entries[device]) for old_index,old_folder,old_entries,_ in history
                          if old_index<start and device in old_entries]
                if any(_same_capture(old_folder,old,entry,screenshot) for old_folder,old in previous):
                    continue
            except (ValueError,TypeError,FileNotFoundError):
                continue
            passing[device]={**entry,'revision':revisions[index]}
        report['pages'][page]=passing
        report['exclusions'][page]={device:exclusions[device] for device in devices & exclusions.keys()}
    return report


def _multi_platform_report(revisions, raw_by_rev, pages, devices, platforms, digest):
    applicable={dev:set() for dev in devices}
    for plat in platforms:
        for dev in plat['devices']:
            applicable[dev].add(plat['id'])

    history_by_slot=defaultdict(list)
    exclusions_by_slot={}
    for index,folder,data in raw_by_rev:
        if not isinstance(data,dict) or data.get('platforms') is None:
            continue
        for page,entries in data.get('pages',{}).items():
            if page not in pages or not isinstance(entries,dict):
                continue
            for device,dev_entry in entries.items():
                if device not in devices or not isinstance(dev_entry,dict):
                    continue
                plat_map=dev_entry.get('platforms')
                if not isinstance(plat_map,dict):
                    continue
                for pid,entry in plat_map.items():
                    if pid in applicable[device]:
                        history_by_slot[(page,device,pid)].append((index,folder,entry))
        for page,dev_map in data.get('exclusions',{}).items():
            if page not in pages or not isinstance(dev_map,dict):
                continue
            for device,exc in dev_map.items():
                if device not in devices or not isinstance(exc,dict):
                    continue
                if 'platforms' in exc and isinstance(exc['platforms'],dict):
                    for pid,item in exc['platforms'].items():
                        if pid in applicable[device]:
                            exclusions_by_slot[(page,device,pid)]=item
                else:
                    for pid in applicable[device]:
                        exclusions_by_slot[(page,device,pid)]=exc

    report={'platforms':platforms,'pages':{},'exclusions':{}}
    for (page,device,pid),history in history_by_slot.items():
        index,folder,entry=history[-1]
        start=len(revisions)-1
        current=digest(start,page,device)
        if current is None:
            continue
        while start>history[0][0] and digest(start-1,page,device)==current:
            start-=1
        if index<start:
            continue
        try:
            screenshot=validate_alpha_entry(folder,entry)
            previous=[(old_folder,old_entry) for old_index,old_folder,old_entry in history if old_index<start]
            if any(_same_capture(old_folder,old,entry,screenshot) for old_folder,old in previous):
                continue
        except (ValueError,TypeError,FileNotFoundError):
            continue
        report['pages'].setdefault(page,{}).setdefault(device,{'platforms':{}})['platforms'][pid]={
            **entry,'revision':revisions[index]
        }

    for (page,device,pid),item in exclusions_by_slot.items():
        if pid in report['pages'].get(page,{}).get(device,{}).get('platforms',{}):
            continue
        report['exclusions'].setdefault(page,{}).setdefault(device,{'platforms':{}})['platforms'][pid]=item
    return report


def _same_capture(folder, previous, entry, screenshot):
    if not isinstance(previous,dict) or previous.get('build')!=entry['build']:
        return False
    if screenshot is None:
        return previous.get('screenshot') is None and previous.get('summary')==entry.get('summary')
    old_screenshot=confined(folder,previous.get('screenshot'))
    return old_screenshot.is_file() and _file_digest(old_screenshot)==_file_digest(screenshot)
