From: the tech lead
To: the PO
Date: 10 February 2026
Subject: payments API, before you promise anything

You asked what the payments API can take. It accepts 50 calls per second. Careful, that is for all the channels of Example Bank together: mobile app, website, branches. When the website has a busy morning, there is less for us.

Above the limit, every call is refused for one minute, ours included.

The payments platform team can grant an exception for a planned event. They want a ticket two weeks ahead, with the expected volume.
