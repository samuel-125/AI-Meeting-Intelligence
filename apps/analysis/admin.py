from django.contrib import admin
from .models import AnalysisEvidence, MeetingActionItem, MeetingAnalysis, MeetingDecision, MeetingSummary

admin.site.register(MeetingAnalysis)
admin.site.register(MeetingSummary)
admin.site.register(MeetingDecision)
admin.site.register(MeetingActionItem)
admin.site.register(AnalysisEvidence)
