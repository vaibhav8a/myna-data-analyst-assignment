# Insight note: Myna Bolo engagement (synthetic data, Aug 2026 – Jan 2027)

Base: 120 registered users (after removing one duplicate), 1,380 events, 450 chatbot interactions.

## Three findings

**1. One chatbot interaction in four is not resolved by the bot, and the most-asked topic resolves worst.**
Of 450 interactions, 74.4% were Answered, 13.3% Escalated and 12.2% Unanswered. Menstrual health is the most common topic (85 interactions) but has the lowest answer rate (68.2%) and the highest escalation rate (17.6%). Nearby services also escalates often (16.9%), which is expected when a user needs a real facility.

**2. Engagement peaked in October and then fell, while new signups stopped.**
Monthly active users went 33 (Aug) → 69 → 102 (Oct) → 87 (Nov) → 52 (Dec). Signups fell from 47 in August to 32 in October, and there are no signups after 28 October. Every signup cohort follows the same shape: around 40 active users in months 1 and 2 after signup (e.g. August cohort: 42 and 42), then less than half that in month 3 (17), and **no user records any event more than 86 days after signing up**. So users either stop at about the three-month mark or the export only covers each user's first ~90 days; that needs confirming before acting on it.

**3. The events log under-records chatbot use.**
119 of 120 users (99.2%) appear in the chatbot_interactions table, but only 90 (75.0%) have a `chatbot_start` event and 100 have `chatbot_message_sent`. Any funnel built from events alone will understate chatbot adoption by about 24 points. Web users also show more repeat use: 72.1% recorded a `return_visit`, against 52.4% on Android and 57.1% on WhatsApp.

## Two recommended actions

1. **Review the unanswered and escalated menstrual-health conversations first.** They are the largest topic with the weakest resolution. Add or rewrite answers for the most frequent unanswered questions, then track the topic's answer rate monthly (target: the 76–78% that General health, Nearby services, Mental wellbeing and Reproductive health reach).
2. **Fix chatbot event tracking and add a re-engagement nudge at around 60 days.** Make sure every chatbot session fires `chatbot_start` so funnel numbers can be trusted. Since activity drops sharply in the third month after signup, test a WhatsApp/Android reminder with new content at about day 60 and compare the next month's activity against a holdout group.

## One limitation and the data I would request

The data has no signups after October and ends mid-January, so falling MAU could be normal churn, a seasonal effect, or simply the lack of new users; this dataset cannot separate them. Before deciding, I would ask for: signups and events for the following months, whether acquisition campaigns paused after October, and an outcome field (e.g. whether an escalated user reached a health worker or service), so that engagement can be linked to impact rather than just activity.
