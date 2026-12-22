from datetime import datetime,timezone,timedelta
import pytest
from radar import db,crm
from radar.research import make_lead,qualify
from radar.website_policy import eligibility,commercial_eligibility
from radar.social_policy import assessment
from test_core import client,candidate
SOURCE="https://www.facebook.com/profile.php?id=12345"
def business():
 l=make_lead(candidate(email="hola@example.com",website="https://example.com",facebook=SOURCE),"PE","Lima")
 l["website_status"]="checked"
 return l
def review(need="content_quality"):
 now=datetime.now(timezone.utc)
 return {"need":need,"source":SOURCE,"findings":"Textos ilegibles y estilos inconsistentes en las piezas revisadas","checked_at":now.isoformat(),"samples":[{"url":"https://www.facebook.com/photo/?fbid="+str(i),"published_at":(now-timedelta(days=7+i)).isoformat(),"reactions":i,"comments":0} for i in range(3)]}
def test_good_website_requires_documented_social_opportunity():
 l=business()
 assert not commercial_eligibility(l)["eligible"]
 l["social_review"]=review()
 assert not eligibility(l)["eligible"]
 assert commercial_eligibility(l)["state"]=="social_opportunity"
def test_good_website_gets_training_and_setup_without_another_website():
 l=business();l["social_review"]=review();qualify(l)
 assert [s["id"] for s in l["recommendations"]]==["social_setup","social_training"]
 assert "ventas" in l["proposal"]["caveat"]
 assert "capacitar" in l["proposal"]["draft"]
def test_missing_web_can_include_landing_for_social_opportunity():
 l=business();l["website"]="";l["social_review"]=review();qualify(l)
 assert "landing" in [s["id"] for s in l["recommendations"]]
@pytest.mark.parametrize("alteration",["old_review","different_profile","no_findings"])
def test_unverified_or_old_reviews_do_not_bypass_website_exclusion(alteration):
 l=business();r=review()
 if alteration=="old_review":r["checked_at"]=(datetime.now(timezone.utc)-timedelta(days=91)).isoformat()
 if alteration=="different_profile":r["source"]="https://www.facebook.com/profile.php?id=98765"
 if alteration=="no_findings":r["findings"]=""
 l["social_review"]=r
 assert not commercial_eligibility(l)["eligible"]
def test_metrics_unknown_are_not_zero_and_duplicates_are_not_a_sample():
 l=business();l["social_review"]=review("low_visible_interaction")
 assert assessment(l)["eligible"]
 l["social_review"]["samples"][0]["reactions"]=None
 assert not assessment(l)["eligible"]
 l["social_review"]["samples"]=[l["social_review"]["samples"][1]]*3
 assert not assessment(l)["eligible"]
def test_old_posts_do_not_demonstrate_current_engagement():
 l=business();l["social_review"]=review("low_visible_interaction")
 for s in l["social_review"]["samples"]:s["published_at"]="2023-02-09T10:00:00+00:00"
 assert not assessment(l)["eligible"]
def test_api_review_makes_existing_web_lead_visible_and_contactable(client):
 crm.init()
 l=db.save_lead(business())
 assert client.get("/api/leads").json()["total"]==0
 r=review();r.pop("checked_at")
 result=client.post("/api/leads/"+l["id"]+"/social-review",json=r)
 assert result.status_code==200
 assert client.get("/api/leads").json()["total"]==1
 assert client.get("/api/leads?presence=social_opportunity").json()["total"]==1
 assert client.patch("/api/leads/"+l["id"],json={"status":"approved"}).status_code==200
 assert crm.create(l["id"],"email")["lead_id"]==l["id"]
 saved=db.save_lead(business())
 assert saved["social_review"]["source"]==SOURCE
def test_review_endpoint_rejects_unknown_metrics_for_engagement(client):
 l=db.save_lead(business());r=review("low_visible_interaction");r.pop("checked_at")
 r["samples"][0]["comments"]=None
 assert client.post("/api/leads/"+l["id"]+"/social-review",json=r).status_code==422
