import os
from collections import Counter

from apps.newsletter.models import Campaign

c = Campaign.objects.get(pk=int(os.environ["CAMPAIGN_ID"]))
print(c.status, dict(Counter(c.recipients.values_list("status", flat=True))))
