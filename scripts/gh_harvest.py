#!/usr/bin/env python3
"""GitHub Actions 初筛: 从全部公开上游收集 CMS 源 → 宽松测速(只剔真死源) → 写 candidate-sources.json。

设计:
- 出口是 GitHub 云 IP, 与家庭出口无关, 因此只做"是不是死的"判断, 不做质量/延迟取舍。
- 只要能回 vod JSON(或 RSS), 不管多慢都留 → 交给 NAS 侧按家庭网络二次筛选。
- 上游: tvbox.clbug.com 的 TVBox 配置 + hafrey1/LunaTV-config(官方) + DaLongZhuaZi/moontv-config
        + shijianus/moontv-source(+films/movie/tv/anime) + vodtv/api。
- 输出 candidate-sources.json: {"updated": ts, "total": N, "api_site": {key: {name, api, n}}}
"""
import urllib.request, urllib.error, ssl, json, re, time, os, sys
from concurrent.futures import ThreadPoolExecutor

PAGE = 'https://tvbox.clbug.com/user.php'
UPSTREAMS = [
    'https://raw.githubusercontent.com/hafrey1/LunaTV-config/HEAD/LunaTV-config.json',
    'https://raw.githubusercontent.com/hafrey1/LunaTV-config/HEAD/LunaTV-config.txt',
    'https://raw.githubusercontent.com/hafrey1/LunaTV-config/HEAD/jin18.json',
    'https://raw.githubusercontent.com/hafrey1/LunaTV-config/HEAD/jingjian.json',
    'https://raw.githubusercontent.com/DaLongZhuaZi/moontv-config/main/config.json',
    'https://raw.githubusercontent.com/shijianus/moontv-source/main/config.json',
    'https://raw.githubusercontent.com/shijianus/moontv-source/main/config-films.json',
    'https://raw.githubusercontent.com/shijianus/moontv-source/main/config-movie.json',
    'https://raw.githubusercontent.com/shijianus/moontv-source/main/config-tv.json',
    'https://raw.githubusercontent.com/shijianus/moontv-source/main/config-anime.json',
    'https://raw.githubusercontent.com/vodtv/api/main/LunaTV-config.json',
    # === 20261219 扩上游: 多多益善 ===
    'https://raw.githubusercontent.com/qianqikun/LunaTV-config/main/LunaTV-config.json',
    'https://raw.githubusercontent.com/qianqikun/LunaTV-config/main/jin18.json',
    'https://raw.githubusercontent.com/qianqikun/LunaTV-config/main/jingjian.json',
    'https://raw.githubusercontent.com/tel9980/LunaTV-config/main/LunaTV-config.json',
    'https://raw.githubusercontent.com/tel9980/LunaTV-config/main/jin18.json',
    'https://raw.githubusercontent.com/tel9980/LunaTV-config/main/jingjian.json',
    'https://raw.githubusercontent.com/kingiu/LunaTV-config/main/LunaTV-config.json',
    'https://raw.githubusercontent.com/kingiu/LunaTV-config/main/jin18.json',
    'https://raw.githubusercontent.com/AndreFamiglietti/LunaTV-config/main/LunaTV-config.json',
    'https://raw.githubusercontent.com/AndreFamiglietti/LunaTV-config/main/jin18.json',
    'https://raw.githubusercontent.com/ysl970/LunaTV-config/main/LunaTV-config.json',
    'https://raw.githubusercontent.com/ysl970/LunaTV-config/main/jin18.json',
    'https://raw.githubusercontent.com/lixu33011/LunaTV-config/main/LunaTV-config.json',
    'https://raw.githubusercontent.com/lixu33011/LunaTV-config/main/jin18.json',
    'https://raw.githubusercontent.com/laboratorys/LunaTV-Config/main/tv.json',
    'https://raw.githubusercontent.com/snowyang228/lunatv-config/main/config.json',
    'https://raw.githubusercontent.com/smallmain/moontv-aggr-config/main/full.json',
    'https://raw.githubusercontent.com/smallmain/moontv-aggr-config/main/lite.json',
    # TVBox sites 数组格式的源池
    'https://raw.githubusercontent.com/zhw350442248/tvbox-source/main/tvbox-config-full.json',
    'https://raw.githubusercontent.com/zhw350442248/tvbox-source/main/tvbox-config.json',
    'https://raw.githubusercontent.com/xinyicang/xinyi-box/main/xinyi.json',
    'https://raw.githubusercontent.com/HowKongFish/tvbox-json/main/merged.json',
    'https://raw.githubusercontent.com/citfhw/tvbox/main/api.json',
    'https://raw.githubusercontent.com/Zenglian990/tvbox/main/tv.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/vod.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/best.json',
    'https://raw.githubusercontent.com/cyccdma-jim/cinema-config/main/config.json',
    'https://raw.githubusercontent.com/cyccdma-jim/cinema-config/main/box_config.json',
    'https://raw.githubusercontent.com/cyccdma-jim/cinema-config/main/sites_extra.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/vod_all.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/best_cn.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/vod_best_full.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/vod_best_m.json',
    'https://raw.githubusercontent.com/allvinhsw/tvbox-vod/main/candidates.json',
]
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36'}
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
SLOW_MS = 3500


def log(*a):
    print(time.strftime('%F %T'), *a, flush=True)


def http_get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout, context=CTX).read().decode('utf8', 'replace')


def parse_sites(obj, sites):
    """支持两种格式: LunaTV api_site(dict) 与 TVBox sites(list)。"""
    if not isinstance(obj, dict):
        return
    for k, s in (obj.get('api_site') or {}).items():
        if not isinstance(s, dict):
            continue
        api = str(s.get('api') or '').strip()
        if not api.startswith('http'):
            continue
        ent = sites.setdefault(api.rstrip('/'), {'api': api, 'name': s.get('name') or k, 'n': 0})
        ent['n'] += 1
    # TVBox sites: [{key,name,type,api,...}] —— 只有 type 0/1 且 api 像 CMS 的收
    for s in (obj.get('sites') or []):
        if not isinstance(s, dict):
            continue
        if s.get('type') not in (0, 1):
            continue
        api = str(s.get('api') or '').strip()
        if not api.startswith('http'):
            continue
        if 'provide/vod' not in api and '.php' not in api and 'apijson' not in api and '/cjapi/' not in api:
            continue
        ent = sites.setdefault(api.rstrip('/'), {'api': api, 'name': s.get('name') or s.get('key') or '', 'n': 0})
        ent['n'] += 1


def harvest():
    sites = {}
    # tvbox.clbug.com 配置页
    try:
        html = http_get(PAGE, 30)
        urls = sorted(set(u for u in re.findall(r'https?://[^\s"\'<>|\\]+', html)
                          if re.search(r'\.(json|txt)(\?|$)', u) or '/api' in u)
                      - {'http://example.com/tvbox.json'})
        log(f'clbug 配置页 URL {len(urls)} 个')
        for u in urls:
            try:
                raw = http_get(u, 15)
            except Exception:
                continue
            m = None
            try:
                m = json.loads(raw)
            except Exception:
                mm = re.search(r'\{.*\}', raw, re.S)
                if mm:
                    try:
                        m = json.loads(mm.group(0))
                    except Exception:
                        pass
            if not isinstance(m, dict):
                continue
            for s in m.get('sites') or []:
                if not isinstance(s, dict) or s.get('type') not in (0, 1):
                    continue
                api = str(s.get('api') or '').strip()
                if not api.startswith('http'):
                    continue
                if 'provide/vod' not in api and not api.endswith('.php') and 'apijson' not in api:
                    continue
                ent = sites.setdefault(api.rstrip('/'), {'api': api, 'name': s.get('name') or '', 'n': 0})
                ent['n'] += 1
    except Exception as e:
        log(f'clbug 拉取失败: {e}')
    n_tvbox = len(sites)
    for u in UPSTREAMS:
        try:
            parse_sites(json.loads(http_get(u, 20)), sites)
        except Exception as e:
            log(f'上游 {u.rsplit("/", 1)[-1]} 拉取失败: {e}')
    log(f'clbug→CMS 源 {n_tvbox}, 含上游池共 {len(sites)} 个')
    return list(sites.values())


def test_api(api):
    """宽松: 只要回 vod JSON / RSS 就算活。带 UA + 协议回退 + 3 次。"""
    candidates = [api]
    alt = api.replace('https://', 'http://', 1) if api.startswith('https://') else api.replace('http://', 'https://', 1)
    candidates.append(alt)
    for u in candidates:
        for _ in range(2):
            t0 = time.time()
            try:
                r = urllib.request.urlopen(
                    urllib.request.Request(u + ('&' if '?' in u else '?') + 'ac=list&pg=1', headers=UA),
                    timeout=10, context=CTX)
                b = r.read(400).decode('utf8', 'replace')
                low = b.lower()
                if ('vod' in low and 'list' in low) or '<rss' in low:
                    return {'ok': True, 'ms': int((time.time() - t0) * 1000)}
            except Exception:
                pass
    return None


def host(a):
    m = re.match(r'https?://([^/:?]+)', a)
    return m.group(1).lower() if m else ''


def dom(h):
    return '.'.join(h.split('.')[-2:])


def main():
    srcs = harvest()
    with ThreadPoolExecutor(24) as ex:
        res = [r for r in ex.map(lambda s: (test_api(s['api']), s), srcs) if r[0]]
    ok = [{'api': s['api'], 'name': s['name'], 'n': s['n'], 'ms': r['ms']} for r, s in res if r]
    log(f'宽松测速: 活 {len(ok)}/{len(srcs)}')
    # 初筛就把明显成人源剔掉(名称关键词); NAS 侧 is_clean 还会做内容级过滤
    ADULT = re.compile(r'🔞|色情|成人|三级|AV\b|福利|伦理|情色|妓|诱惑|巨乳|91麻豆|杏吧|淫|嫖|操|做爱|无码|有码|少妇|萝莉|绝世|AVZY|黄色')
    before = len(ok)
    ok = [s for s in ok if not ADULT.search(s['name'] or '')]
    log(f'成人源(按名)剔除 {before - len(ok)}, 余 {len(ok)}')
    api_site = {}
    for s in sorted(ok, key=lambda x: (x['ms'], x['api'])):
        h = host(s['api'])
        key = re.sub(r'[^a-z0-9]+', '-', h).strip('-') or 'src'
        k, i = key, 2
        while k in api_site:
            k = f'{key}-{i}'
            i += 1
        api_site[k] = {'name': (s['name'] or h)[:30], 'api': s['api'], 'detail': ('https://' if s['api'].startswith('https') else 'http://') + h}
    out = {'updated': time.strftime('%Y-%m-%d %H:%M:%S'), 'total': len(api_site), 'api_site': api_site}
    with open('candidate-sources.json', 'w', encoding='utf8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    log(f'已写 candidate-sources.json: {len(api_site)} 源')


if __name__ == '__main__':
    main()
