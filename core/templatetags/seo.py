from django import template
from django.conf import settings
from django.utils.safestring import mark_safe

register = template.Library()


class CaptureNode(template.Node):
    def __init__(self, nodelist, var_name):
        self.nodelist = nodelist
        self.var_name = var_name

    def render(self, context):
        # Render the contents, collapse whitespace/newlines, and store the results instead of outputting it.
        context[self.var_name] = mark_safe(" ".join(self.nodelist.render(context).split()))
        return ""
    

@register.tag
def capture(parser, token):
    """{% capture name %}...{% endcapture %} saves rendered output into a variable so it can be reused."""
    bits = token.split_contents()
    if len(bits) != 2:
        raise template.TemplateSyntaxError("Usage: {% capture name %}...{% endcapture %}")
    nodelist = parser.parse(("endcapture",))
    parser.delete_first_token()
    return CaptureNode(nodelist, bits[1])


@register.filter
def absolute_url(value):
    """Turn '/media/x.jpg' into 'https://site/media/x.jpg'. Already-absolute URLs (e.g. S3) pass through."""
    value = str(value or "")
    if value.startswith("/"):
        return settings.SITE_URL + value
    return value