import sys

APPLICATIONS = {
    "twtri": "api,web",
    "earn-deal": "activities-service,ai-service,earndeal-web,family-service,identity-service,rewards-service",
    "ezmenu": "commerce-service,ezmeal-service,ezmenu-web,identity-service,operator-web,restaurant-service,storefront-web",
    "ezplates": "ezplates",
    "futbalio": "feud-service,football-service,futbalio-web,identity-service,ingestion-worker",
    "notslyapp": "web",
    "snotra": "api,ui"
}

print(APPLICATIONS[sys.argv[1].split("/")[1]])
