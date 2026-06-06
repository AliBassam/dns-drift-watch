"""DNS resolution — talks directly to authoritative nameservers when asked."""

from __future__ import annotations

import dns.exception
import dns.message
import dns.name
import dns.query
import dns.rdatatype
import dns.resolver


DEFAULT_TIMEOUT = 5.0


def _normalize_rdata(rtype: str, rdata) -> str:
    """Canonical string form of an rdata, so comparisons are stable."""
    s = rdata.to_text().strip()
    # TXT records come quoted; strip surrounding quotes for human-friendly diff
    if rtype == "TXT" and s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    # MX is "<pref> <exchange>" — keep as-is; preference matters
    return s


def _public_resolve(qname: str, rtype: str) -> list[str]:
    resolver = dns.resolver.Resolver(configure=True)
    resolver.lifetime = DEFAULT_TIMEOUT
    try:
        answer = resolver.resolve(qname, rtype, raise_on_no_answer=False)
    except dns.resolver.NXDOMAIN:
        return []
    except dns.resolver.NoAnswer:
        return []
    return [_normalize_rdata(rtype, r) for r in answer]


def get_authoritative_nameservers(domain: str) -> list[str]:
    """Return resolved IPs for the domain's NS records (via public resolver)."""
    ns_names = _public_resolve(domain, "NS")
    ips: list[str] = []
    for ns in ns_names:
        ns = ns.rstrip(".")
        for ip in _public_resolve(ns, "A"):
            ips.append(ip)
    # de-dupe, preserve order
    seen, out = set(), []
    for ip in ips:
        if ip not in seen:
            seen.add(ip)
            out.append(ip)
    return out


def query_records(
    domain: str,
    rtype: str,
    *,
    authoritative: bool = True,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[list[str], str | None]:
    """Return (values, nameserver_used). Raises on hard failure."""
    if not authoritative:
        return _public_resolve(domain, rtype), None

    ns_ips = get_authoritative_nameservers(domain)
    if not ns_ips:
        # fallback to public resolver if NS lookup failed
        return _public_resolve(domain, rtype), None

    last_err: Exception | None = None
    qname = dns.name.from_text(domain)
    rdtype = dns.rdatatype.from_text(rtype)
    q = dns.message.make_query(qname, rdtype)

    for ip in ns_ips:
        try:
            resp = dns.query.udp(q, ip, timeout=timeout)
            values: list[str] = []
            for rrset in resp.answer:
                if rrset.rdtype != rdtype:
                    continue
                for rdata in rrset:
                    values.append(_normalize_rdata(rtype, rdata))
            return values, ip
        except (dns.exception.Timeout, OSError) as e:
            last_err = e
            continue

    if last_err is not None:
        raise last_err
    return [], None
