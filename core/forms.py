class AccessibleErrorsMixin:
    """After validation, mark invalid fields and link them to their error messages for screen readers."""

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name not in self.fields:
                continue
            attrs = self.fields[name].widget.attrs
            attrs["aria-invalid"] = "true"
            described_by = [f"id_{name}_error"]
            if self.fields[name].help_text:
                described_by.append(f"id_{name}_helptext")
            attrs["aria-describedby"] = " ".join(described_by)