"""Declarative project/revision configuration; no product-specific paths."""
from pathlib import Path
import json, re, math

class ConfigError(ValueError):
    pass

def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,159}', value) or value in {'.','..'}:
        raise ConfigError('Invalid identifier')
    return value

def confined(root, relative):
    root = Path(root).resolve()
    if not isinstance(relative, str) or '\\' in relative or Path(relative).is_absolute():
        raise ConfigError('Invalid relative path')
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ConfigError('Path escapes configured root')
    return target

def covered_image(root, manifest, page, device):
    if page not in manifest['states'] or device not in [d['id'] for d in manifest['devices']]:
        raise ConfigError('Unknown page or device')
    template = manifest.get('image_template','screens/{device}/{state}.png')
    return confined(root, template.format(device=device,state=page))

def validate_live_previews(root, manifest):
    previews = manifest.get('live_previews', {})
    if not isinstance(previews, dict) or previews.keys() - set(manifest['states']):
        raise ConfigError('Live previews must reference existing pages')
    for relative in previews.values():
        if not isinstance(relative, str) or any(part in {'', '.', '..'} for part in relative.split('/')):
            raise ConfigError('Live previews require a relative HTML path')
        if relative == 'index.html':
            raise ConfigError('The revision index is reserved for the review viewer')
        path = confined(root, relative)
        if path.suffix.lower() != '.html' or not path.is_file():
            raise ConfigError('Missing live preview HTML: ' + relative)

def normalize_platforms(data, manifest):
    raw = data.get('platforms')
    if raw is None:
        return None
    if not isinstance(raw, list) or not raw:
        raise ConfigError('Expected non-empty platforms list')
    all_devices = [device['id'] for device in manifest['devices']]
    device_set = set(all_devices)
    seen = set()
    platforms = []
    for item in raw:
        if not isinstance(item, dict):
            raise ConfigError('Invalid platform entry')
        pid = identifier(item.get('id'))
        if pid in seen:
            raise ConfigError('Duplicate platform id: ' + pid)
        seen.add(pid)
        label = item.get('label')
        if not isinstance(label, str) or not label.strip():
            raise ConfigError('Platform requires a label: ' + pid)
        if 'devices' in item and item['devices'] is not None:
            if not isinstance(item['devices'], list) or not item['devices']:
                raise ConfigError('Platform devices must be a non-empty list: ' + pid)
            p_devices = []
            for dev in item['devices']:
                if dev not in device_set or dev in p_devices:
                    raise ConfigError('Invalid platform device for ' + pid)
                p_devices.append(dev)
        else:
            p_devices = list(all_devices)
        platforms.append({'id': pid, 'label': label.strip(), 'devices': p_devices})
    return platforms

def validate_alpha_entry(root,entry):
    if not isinstance(entry,dict):
        raise ConfigError('Unknown implementation evidence device')
    status = entry.get('status')
    if status == 'alpha':
        if entry.get('environment')!='simulator' or entry.get('result')!='passed':
            raise ConfigError('Expected passing Alpha simulator evidence')
        if any(not isinstance(entry.get(key),str) or not entry[key].strip() for key in ('build','summary')):
            raise ConfigError('Alpha evidence requires a build and test summary')
        screenshot=confined(root,entry.get('screenshot'))
        if not screenshot.is_file() or screenshot.suffix.lower() not in {'.png','.jpg','.jpeg','.webp'}:
            raise ConfigError('Missing or unsupported Alpha simulator screenshot')
        if 'report' in entry and not confined(root,entry['report']).is_file():
            raise ConfigError('Missing Alpha test report')
        return screenshot
    if status in {'done', 'implemented'}:
        if any(not isinstance(entry.get(key),str) or not entry[key].strip() for key in ('build','summary')):
            raise ConfigError('Development evidence requires a build and summary')
        screenshot = None
        if entry.get('screenshot') is not None:
            screenshot=confined(root,entry.get('screenshot'))
            if not screenshot.is_file() or screenshot.suffix.lower() not in {'.png','.jpg','.jpeg','.webp'}:
                raise ConfigError('Missing or unsupported development screenshot')
        if entry.get('report') is not None and not confined(root,entry['report']).is_file():
            raise ConfigError('Missing development report')
        return screenshot
    raise ConfigError('Expected passing Alpha simulator evidence')

def _validate_exclusion(exception, context):
    if (not isinstance(exception,dict) or exception.get('kind') not in {'not_implemented','out_of_scope'}
        or not isinstance(exception.get('reason'),str) or not exception['reason'].strip()):
        raise ConfigError('Alpha exclusions require a reason: '+context)

def validate_implementation_evidence(root, manifest):
    path=confined(root,'implementation-evidence.json')
    if not path.exists():
        return
    data=json.loads(path.read_text())
    if not isinstance(data,dict) or not isinstance(data.get('pages'),dict):
        raise ConfigError('Expected implementation evidence pages')
    devices={device['id'] for device in manifest['devices']}
    platforms = normalize_platforms(data, manifest)
    exclusions=data.get('exclusions',{})
    if platforms is None:
        if not isinstance(exclusions,dict) or exclusions.keys()-data['pages'].keys():
            raise ConfigError('Alpha exclusions must reference a registered page')
        for page,entries in data['pages'].items():
            if page not in manifest['states'] or not isinstance(entries,dict):
                raise ConfigError('Unknown implementation evidence page')
            excluded=exclusions.get(page,{})
            if not isinstance(excluded,dict) or excluded.keys()-devices or excluded.keys()&entries.keys():
                raise ConfigError('Invalid Alpha exclusions: '+page)
            for exception in excluded.values():
                _validate_exclusion(exception, page)
            missing=devices-entries.keys()-excluded.keys()
            if missing:
                raise ConfigError('Missing Alpha simulator evidence for '+page+': '+', '.join(sorted(missing)))
            for device,entry in entries.items():
                if device not in devices:
                    raise ConfigError('Unknown implementation evidence device')
                validate_alpha_entry(root,entry)
        return
    applicable={dev:set() for dev in devices}
    for plat in platforms:
        for dev in plat['devices']:
            applicable[dev].add(plat['id'])
    if not isinstance(exclusions,dict) or exclusions.keys()-set(manifest['states']):
        raise ConfigError('Development exclusions must reference a known page')
    for page,entries in data['pages'].items():
        if page not in manifest['states'] or not isinstance(entries,dict):
            raise ConfigError('Unknown implementation evidence page')
        for device,entry in entries.items():
            if device not in devices:
                raise ConfigError('Unknown implementation evidence device')
            if not isinstance(entry,dict) or not isinstance(entry.get('platforms'),dict):
                raise ConfigError('Expected platform entries for '+page+' / '+device)
            for pid,dev_entry in entry['platforms'].items():
                if pid not in applicable[device]:
                    raise ConfigError('Unknown or inapplicable platform '+str(pid)+' for '+device)
                validate_alpha_entry(root,dev_entry)
    for page,dev_map in exclusions.items():
        if not isinstance(dev_map,dict) or dev_map.keys()-devices:
            raise ConfigError('Invalid development exclusions: '+page)
        page_entries=data['pages'].get(page,{})
        for device,exc in dev_map.items():
            if not isinstance(exc,dict):
                raise ConfigError('Invalid development exclusions: '+page)
            passing=set(page_entries.get(device,{}).get('platforms',{}).keys()) if isinstance(page_entries.get(device),dict) else set()
            if 'platforms' in exc:
                if not isinstance(exc['platforms'],dict) or exc['platforms'].keys()-applicable[device] or exc['platforms'].keys()&passing:
                    raise ConfigError('Invalid platform exclusions: '+page+' / '+device)
                for exception in exc['platforms'].values():
                    _validate_exclusion(exception, page)
            else:
                if passing:
                    raise ConfigError('Invalid platform exclusions: '+page+' / '+device)
                _validate_exclusion(exc, page)

def normalize_themes(raw):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConfigError('Expected themes object')
    items = raw.get('items')
    if not isinstance(items, list) or not items:
        raise ConfigError('Expected non-empty themes.items list')
    label = raw.get('label', '主题')
    if not isinstance(label, str) or not label.strip():
        raise ConfigError('Theme group requires a label')
    seen_ids = set()
    seen_prefixes = set()
    normalized = []
    for item in items:
        if not isinstance(item, dict):
            raise ConfigError('Invalid theme entry')
        tid = identifier(item.get('id'))
        if tid in seen_ids:
            raise ConfigError('Duplicate theme id: ' + tid)
        seen_ids.add(tid)
        tlabel = item.get('label')
        if not isinstance(tlabel, str) or not tlabel.strip():
            raise ConfigError('Theme requires a label: ' + tid)
        prefix = item.get('prefix')
        if not isinstance(prefix, str) or not prefix.strip():
            raise ConfigError('Theme requires a non-empty prefix: ' + tid)
        if prefix in seen_prefixes:
            raise ConfigError('Duplicate theme prefix: ' + prefix)
        seen_prefixes.add(prefix)
        entry = {'id': tid, 'label': tlabel.strip(), 'prefix': prefix}
        accent = item.get('accent')
        if accent is not None:
            if not isinstance(accent, str) or not re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?', accent.strip()):
                raise ConfigError('Invalid theme accent color: ' + tid)
            entry['accent'] = accent.strip()
        for key in ('label_prefixes', 'label_suffixes'):
            vals = item.get(key)
            if vals is not None:
                if not isinstance(vals, list) or any(not isinstance(v, str) or not v for v in vals):
                    raise ConfigError(f'Invalid theme {key}: ' + tid)
                entry[key] = vals
        normalized.append(entry)
    default_id = raw.get('default')
    if default_id is None:
        default_id = normalized[0]['id']
    elif default_id not in seen_ids:
        raise ConfigError('Unknown default theme: ' + str(default_id))
    return {'label': label.strip(), 'default': default_id, 'items': normalized}

def _validate_relative_html(url, context):
    if (not isinstance(url, str) or '\\' in url or Path(url).is_absolute()
        or any(part in {'', '.', '..'} for part in url.split('/'))
        or not url.lower().endswith('.html') or url == 'index.html'):
        raise ConfigError(context + ' requires a relative HTML path')
    return url

def _validate_theme_states(states_raw, themes, context):
    if not isinstance(states_raw, dict) or not states_raw:
        raise ConfigError('Invalid ' + context + ' states map')
    valid_themes = {t['id'] for t in themes['items']} if themes else None
    states_map = {}
    for tid, sid in states_raw.items():
        tid = identifier(tid)
        if valid_themes is not None and tid not in valid_themes:
            raise ConfigError('Unknown ' + context + ' theme: ' + tid)
        states_map[tid] = identifier(sid)
    return states_map

def normalize_live_draft(raw, themes, mounts=None):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConfigError('Expected live_draft object')
    ident = identifier(raw.get('id', 'live-draft'))
    label = raw.get('label')
    if not isinstance(label, str) or not label.strip():
        raise ConfigError('live_draft requires a label')
    url = _validate_relative_html(raw.get('url'), 'live_draft')
    entry = {
        'id': ident,
        'label': label.strip(),
        'url': url,
        'section_label': raw.get('section_label', '静态设计稿').strip() if isinstance(raw.get('section_label', '静态设计稿'), str) and raw.get('section_label', '静态设计稿').strip() else '静态设计稿',
        'prefer_static_pages': bool(raw.get('prefer_static_pages', False)),
    }
    desc = raw.get('description')
    if desc is not None:
        if not isinstance(desc, str):
            raise ConfigError('Invalid live_draft description')
        if desc.strip():
            entry['description'] = desc.strip()
    if raw.get('state') is not None:
        entry['state'] = identifier(raw['state'])
    if raw.get('states') is not None:
        entry['states'] = _validate_theme_states(raw['states'], themes, 'live_draft')
    if raw.get('tabs') is not None:
        if not isinstance(raw['tabs'], dict) or not raw['tabs']:
            raise ConfigError('Invalid live_draft tabs map')
        mounts = mounts or {}
        tabs = {}
        for tab_id, cfg in raw['tabs'].items():
            tab_id = identifier(tab_id)
            if not isinstance(cfg, dict):
                raise ConfigError('Invalid live_draft tab entry: ' + tab_id)
            t_entry = {'url': _validate_relative_html(cfg.get('url'), 'live_draft tab ' + tab_id)}
            if cfg.get('mount') is not None:
                mname = identifier(cfg['mount'])
                if mname not in mounts:
                    raise ConfigError('Unknown live_draft tab mount: ' + mname)
                t_entry['mount'] = mname
            if cfg.get('state') is not None:
                t_entry['state'] = identifier(cfg['state'])
            if cfg.get('states') is not None:
                t_entry['states'] = _validate_theme_states(cfg['states'], themes, 'live_draft tab ' + tab_id)
            if cfg.get('return_tabs') is not None:
                rt = cfg['return_tabs']
                if not isinstance(rt, list) or any(not isinstance(x, str) for x in rt):
                    raise ConfigError('Invalid live_draft return_tabs: ' + tab_id)
                t_entry['return_tabs'] = [identifier(x) for x in rt]
            tabs[tab_id] = t_entry
        entry['tabs'] = tabs
    return entry

class Project:
    def __init__(self, filename):
        self.filename = Path(filename).resolve()
        self.base = self.filename.parent
        self.config_version = self.filename.stat().st_mtime_ns
        self.raw = json.loads(self.filename.read_text())
        if self.raw.get('schema_version') != 1:
            raise ConfigError('Expected schema_version 1')
        self.id = identifier(self.raw['id'])
        self.current = identifier(self.raw['current_revision'])
        self.data_dir = (self.base / self.raw.get('data_dir', '.rig')).resolve()
        self.revisions = {}
        for rev in self.raw['revisions']:
            ident = identifier(rev['id'])
            if ident in self.revisions:
                raise ConfigError('Duplicate revision')
            self.revisions[ident] = rev
        if self.current not in self.revisions:
            raise ConfigError('Unknown current revision')
        self.prefix = self.raw.get('issue_prefix', 'RIG')
        identifier(self.prefix)
        self.themes = normalize_themes(self.raw.get('themes'))
        self.live_draft = normalize_live_draft(self.raw.get('live_draft'), self.themes, self.raw.get('mounts'))

    def revision(self, ident=None):
        ident = ident or self.current
        if ident not in self.revisions:
            raise ConfigError('Unknown revision')
        rev = self.revisions[ident]
        root = (self.base / rev['root']).resolve()
        manifest = json.loads(confined(root, rev.get('manifest','coverage.json')).read_text())
        states = manifest['states']; devices = manifest['devices']
        if not states or len(set(states)) != len(states):
            raise ConfigError('Empty or duplicate states')
        for state in states: identifier(state)
        ids = [identifier(d['id']) for d in devices]
        if not ids or len(set(ids)) != len(ids):
            raise ConfigError('Empty or duplicate devices')
        for d in devices:
            if any(isinstance(d.get(k), bool) or not isinstance(d.get(k),(int,float)) or not math.isfinite(d[k]) or d[k]<=0 for k in ['w','h']):
                raise ConfigError('Device w/h must be positive numbers')
        return root, manifest

    def image(self, revision, page, device):
        root, manifest = self.revision(revision)
        return covered_image(root, manifest, page, device)

    def is_closed(self, status):
        prefixes=self.raw.get('closed_status_prefixes',['已完成','已撤回','已验收','已合并处理','已解决','已关闭'])
        return isinstance(status,str) and status.startswith(tuple(prefixes))

    def validate_assets(self, revision=None, require_alpha=False):
        ident=revision or self.current;root,manifest=self.revision(ident);count=0
        from .components import load
        load(self,ident)
        validate_live_previews(root,manifest)
        validate_implementation_evidence(root,manifest)
        if require_alpha:
            from .implementation import implementation_report
            report=implementation_report(self,ident)
            platforms=report.get('platforms')
            if platforms:
                missing_items=[]
                for page in manifest['states']:
                    page_entries=report['pages'].get(page,{})
                    page_exclusions=report['exclusions'].get(page,{})
                    for plat in platforms:
                        for device in plat['devices']:
                            done=plat['id'] in page_entries.get(device,{}).get('platforms',{})
                            excl=plat['id'] in page_exclusions.get(device,{}).get('platforms',{})
                            if not done and not excl:
                                missing_items.append(f'{page}/{device}/{plat["id"]}')
                if missing_items:
                    raise ConfigError(f'开发进度验收未完成：{len(missing_items)} 项未登记有效进度或范围例外：'
                                      +', '.join(missing_items[:8]))
            else:
                missing_pages=[page for page in manifest['states'] if page not in report['pages']]
                if missing_pages:
                    raise ConfigError(f'Alpha 开发验收未完成：{len(missing_pages)} 个页面未登记有效测试或范围例外：'
                                      +', '.join(missing_pages[:8]))
                devices={device['id'] for device in manifest['devices']}
                for page,entries in report['pages'].items():
                    missing=devices-entries.keys()-report['exclusions'][page].keys()
                    if missing:
                        raise ConfigError('Alpha 开发验收未完成，待重测：'+page+' / '+', '.join(sorted(missing)))
        for device in manifest['devices']:
            for state in manifest['states']:
                if not self.image(ident,state,device['id']).is_file():raise ConfigError('Missing image: '+device['id']+'/'+state)
                count+=1
        from .lottie_tools import inspect_animation
        for item in manifest.get('animations',[]):
            report=inspect_animation(json.loads(confined(root,item['path']).read_text()))
            if report['errors']:raise ConfigError('Invalid animation '+item.get('id','')+': '+str(report['errors']))
        return count

    def public(self, revision=None):
        revision = revision or self.current
        root, manifest = self.revision(revision)
        live_draft = None
        if self.live_draft and confined(root, self.live_draft['url']).is_file():
            live_draft = dict(self.live_draft)
            if live_draft.get('tabs'):
                mounts = self.raw.get('mounts', {})
                available_tabs = {}
                for tid, cfg in live_draft['tabs'].items():
                    base_dir = (self.base / mounts[cfg['mount']]).resolve() if cfg.get('mount') else root
                    if confined(base_dir, cfg['url']).is_file():
                        available_tabs[tid] = cfg
                if available_tabs:
                    live_draft['tabs'] = available_tabs
                else:
                    live_draft.pop('tabs', None)
        return {'id':self.id,'title':self.raw.get('title',self.id),'description':self.raw.get('description',''),
                'revision':revision,'currentRevision':self.current,
                'designVersion':self.revisions[revision].get('design_version',revision),
                'designStatus':self.revisions[revision].get('design_status','draft'),
                'revisions':[{'id':k,'label':v.get('label',k)} for k,v in self.revisions.items()],
                'manifest':manifest,'groups':self.raw.get('groups',[]),'links':self.raw.get('links',[]),
                'themes':self.themes,'liveDraft':live_draft,
                'aliases':self.raw.get('aliases',{}),'storageKey':'tailorbird-rig:'+self.id+':'+__import__('hashlib').sha256(str(self.filename).encode()).hexdigest()[:12]}
