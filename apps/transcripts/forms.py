from __future__ import annotations

from django import forms

from apps.meetings.models import MeetingFile, MeetingParticipant
from .models import Speaker, TranscriptSegment


class BootstrapFormMixin:
    def _bootstrapify(self):
        for name, field in self.fields.items():
            widget = field.widget
            existing = widget.attrs.get("class", "")
            if isinstance(widget, forms.CheckboxInput):
                classes = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                classes = "form-select"
            else:
                classes = "form-control"
            widget.attrs["class"] = f"{existing} {classes}".strip()


class StartTranscriptionForm(BootstrapFormMixin, forms.Form):
    audio_file = forms.ModelChoiceField(queryset=MeetingFile.objects.none())
    language = forms.CharField(max_length=50, required=False, help_text="Optional language code hint (e.g. en). Leave blank for auto-detect when supported.")

    def __init__(self, *args, meeting=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = MeetingFile.objects.filter(meeting=meeting, file_type=MeetingFile.FileType.AUDIO).order_by("-created_at")
        self.fields["audio_file"].queryset = qs
        self.fields["audio_file"].label_from_instance = lambda obj: f"{obj.original_name} ({obj.size_display})"
        self._bootstrapify()


class SpeakerAssignmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Speaker
        fields = ["display_name", "participant"]

    def __init__(self, *args, meeting=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = MeetingParticipant.objects.filter(meeting=meeting).order_by("name")
        self.fields["participant"].queryset = qs
        self.fields["participant"].required = False
        self.fields["participant"].empty_label = "- No participant mapping -"
        self._bootstrapify()


class SegmentEditForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = TranscriptSegment
        fields = ["text", "speaker"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, transcript=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["speaker"].queryset = Speaker.objects.filter(transcript=transcript).order_by("label")
        self.fields["speaker"].required = False
        self._bootstrapify()
