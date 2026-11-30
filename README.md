# AdGuard Home BT/PT DNS 白名单

防止 anti-AD / HaGeZi Anti-Piracy 等广告过滤列表误杀 BT tracker 与 PT 站域名。

## AdGuard Home 订阅

过滤器 → 自定义过滤规则 → 添加订阅：

```
https://cdn.jsdelivr.net/gh/zongolia/adguard-bt-whitelist@main/bt-dns-whitelist.txt
```

## 覆盖范围

- 公开 HTTP(S)/UDP tracker
- DHT 引导节点
- 20 个常见 PT 站（含子域通配）
