"""robots.txt rules as search engines read them (RFC 9309).

Python's urllib.robotparser ignores the wildcards sites actually use ("/*page=*",
"*page=2$") and applies the first matching rule instead of the most specific one, so it
both allows pages a site has closed and blocks pages it has opened.
"""
import re
from urllib.parse import unquote, urlsplit


def _pattern(rule):
    end = rule.endswith('$')
    body = unquote(rule[:-1] if end else rule)
    return re.compile('.*'.join(re.escape(part) for part in body.split('*')) + ('$' if end else ''))


class Robots:
    def __init__(self, text, agent):
        """Keep the rules of the group naming `agent`, or of the "*" group when none does."""
        token = re.split(r'[/\s]', agent)[0].lower()
        groups, agents, in_rules = {}, [], False
        for line in text.splitlines():
            key, _, value = line.split('#')[0].partition(':')
            key, value = key.strip().lower(), value.strip()
            if key == 'user-agent':
                if in_rules: agents, in_rules = [], False
                agents.append(value.lower())
                groups.setdefault(value.lower(), [])
            elif key in ('allow', 'disallow', 'crawl-delay'):
                in_rules = True
                for name in agents: groups[name].append((key, value))
        rules = groups.get(token, groups.get('*', []))
        self.rules = [(len(v), k == 'allow', _pattern(v)) for k, v in rules if k != 'crawl-delay' and v]
        self.delay = 0.0
        for key, value in rules:
            if key == 'crawl-delay':
                try: self.delay = float(value)
                except ValueError: pass

    def can_fetch(self, url):
        parts = urlsplit(url)
        if parts.path == '/robots.txt': return True
        path = unquote((parts.path or '/') + ('?' + parts.query if parts.query else ''))
        # The longest matching rule wins; "allow" wins a tie.
        matching = [(length, allow) for length, allow, rx in self.rules if rx.match(path)]
        return max(matching)[1] if matching else True
