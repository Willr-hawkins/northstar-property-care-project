from collections import Counter
from html.parser import HTMLParser

SKIPPED_INPUT_TYPES = {"hidden", "submit", "button", "reset", "image"}


class AccessibilityAudit(HTMLParser):
    """Reads a page's HTML and records the structural accessibility problems it can find."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = ""
        self._in_title = False
        self._seen_title = False
        self.headings = []
        self.ids = []
        self.hrefs = []
        self.fragment_targets = []
        self.images_missing_alt = []
        self.label_targets = set()
        self.controls = []
        self._label_depth = 0
        self._name_stack = []
        self.unnamed = []
        self.hidden_but_focusable = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = {key: (value or "") for key, value in attrs}

        if tag == "html":
            self.lang = attrs.get("lang", "").strip()
        elif tag == "title" and not self._seen_title:
            self._in_title = True
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append(int(tag[1]))

        if "id" in attrs:
            self.ids.append(attrs["id"])

        if tag == "a" and "href" in attrs:
            href = attrs["href"]
            self.hrefs.append(href)
            if href.startswith("#") and len(href) > 1:
                self.fragment_targets.append(href[1:])

        if tag == "img":
            if "alt" not in attrs:
                self.images_missing_alt.append(attrs.get("src", "(no src)"))
            elif attrs["alt"].strip() and self._name_stack:
                self._name_stack[-1][2] = True  # an image with alt text names its link/button

        if tag == "label":
            self._label_depth += 1
            if attrs.get("for"):
                self.label_targets.add(attrs["for"])

        if tag in {"input", "select", "textarea"}:
            if not (tag == "input" and attrs.get("type", "text") in SKIPPED_INPUT_TYPES):
                has_own_name = bool(attrs.get("aria-label") or attrs.get("aria-labelledby"))
                description = f'<{tag} name="{attrs.get("name", "")}">'
                self.controls.append((description, attrs.get("id"), has_own_name, self._label_depth > 0))

        if tag in {"a", "button"}:
            description = f'<{tag} {attrs.get("href") or attrs.get("id") or attrs.get("class", "")}>'
            # aria-hidden removes an element from the accessibility tree, so it needs no name,
            # but it must also be taken out of the tab order or keyboard users land on "nothing".
            is_hidden = attrs.get("aria-hidden") == "true"
            if is_hidden and attrs.get("tabindex") != "-1":
                self.hidden_but_focusable.append(description)
            has_own_name = is_hidden or bool(attrs.get("aria-label") or attrs.get("aria-labelledby"))
            self._name_stack.append([tag, description, has_own_name])

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title = False
            self._seen_title = True
        elif tag == "label":
            self._label_depth = max(0, self._label_depth - 1)
        elif tag in {"a", "button"} and self._name_stack and self._name_stack[-1][0] == tag:
            _, description, has_name = self._name_stack.pop()
            if not has_name:
                self.unnamed.append(description)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if data.strip() and self._name_stack:
            self._name_stack[-1][2] = True

    def problems(self):
        found = []
        if not self.lang:
            found.append("<html> has no lang attribute")
        if not self.title.strip():
            found.append("page has no <title>")
        h1_count = self.headings.count(1)
        if h1_count != 1:
            found.append(f"expected exactly one <h1>, found {h1_count}")
        for previous, current in zip(self.headings, self.headings[1:]):
            if current > previous + 1:
                found.append(f"heading level skips from h{previous} to h{current}")
        for element_id, count in Counter(self.ids).items():
            if count > 1:
                found.append(f'id="{element_id}" is used {count} times')
        for target in self.fragment_targets:
            if target not in self.ids:
                found.append(f'link to "#{target}" has no matching id')
        for src in self.images_missing_alt:
            found.append(f"<img src={src}> has no alt attribute")
        for description, control_id, has_own_name, inside_label in self.controls:
            if not (has_own_name or inside_label or (control_id and control_id in self.label_targets)):
                found.append(f"{description} has no label")
        for description in self.unnamed:
            found.append(f"{description} has no accessible name")
        for description in self.hidden_but_focusable:
            found.append(f'{description} is aria-hidden but still focusable (add tabindex="-1")')
        return found


def audit_html(html):
    return AccessibilityAudit(html)