from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from rest_framework.test import APITestCase
from .models import Material, IssueOrder, OrderEvent
from .services import transition

class WarehouseTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="owner", password="pass123")
        self.other = User.objects.create_user(username="other", password="pass123")
        self.paper = Material.objects.create(name="Бумага", sku="P1", category="office", available=10)
        self.gloves = Material.objects.create(name="Перчатки", sku="G1", category="lab", available=5)
        self.client.force_login(self.owner)

    def create(self, quantity=3, material=None):
        response = self.client.post("/api/orders/", {"material":(material or self.paper).pk,"quantity":quantity,"purpose":"Практика"}, format="json")
        self.assertEqual(response.status_code,201,response.data)
        return IssueOrder.objects.get(pk=response.data["id"])

    def act(self, order, action):
        return self.client.post(f"/api/orders/{order.pk}/transition/", {"action":action}, format="json")

    def refresh(self, order, stock, status):
        order.refresh_from_db(); self.paper.refresh_from_db()
        self.assertEqual(order.status,status)
        self.assertEqual(self.paper.available,stock)

    def test_01_create_and_history(self):
        o=self.create()
        self.assertEqual(o.status,"draft");self.assertEqual(o.events.count(),1)
        self.assertEqual(o.events.first().actor,self.owner)
        self.assertEqual(self.client.get(f"/api/orders/{o.pk}/history/").data[0]["kind"],"created")

    def test_02_reserve_issue_and_history(self):
        o=self.create()
        self.assertEqual(self.act(o,"reserve").status_code,200);self.refresh(o,7,"reserved")
        self.assertEqual(self.act(o,"issue").status_code,200);self.refresh(o,7,"issued")
        self.assertEqual(list(o.events.values_list("kind",flat=True)),["issued","reserved","created"])

    def test_03_forbidden_transition(self):
        o=self.create()
        self.assertEqual(self.act(o,"issue").status_code,400);self.refresh(o,10,"draft")
        self.assertEqual(o.events.count(),1)
        self.act(o,"reserve");self.act(o,"issue")
        self.assertEqual(self.act(o,"reserve").status_code,400);self.refresh(o,7,"issued")
        self.assertEqual(o.events.count(),3)

    def test_04_transaction_rolls_back(self):
        o=self.create()
        # Имитируем сбой журнала после изменения остатка и статуса.
        with patch("warehouse.services.record_event", side_effect=IntegrityError("Учебный сбой истории")):
            with self.assertRaises(IntegrityError):
                transition(o.pk,self.owner,"reserve")
        self.refresh(o,10,"draft")
        self.assertEqual(o.events.count(),1)

    def test_05_other_user_cannot_access(self):
        o=self.create();self.client.force_login(self.other)
        self.assertEqual(self.client.get("/api/orders/").data,[])
        url=f"/api/orders/{o.pk}/"
        for response in [self.client.get(url),self.client.patch(url,{"quantity":2},format="json"),
                         self.client.delete(url),self.client.get(url+"history/"),self.act(o,"reserve")]:
            self.assertEqual(response.status_code,404)
        self.refresh(o,10,"draft")

    def test_06_delete_and_audit(self):
        o=self.create(); url=f"/api/orders/{o.pk}/"
        # Отмена подтверждения UI не посылает DELETE; серверный GET сохраняет запись.
        self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(self.client.delete(url).status_code,204)
        self.assertFalse(IssueOrder.objects.filter(pk=o.pk).exists())
        self.assertTrue(OrderEvent.objects.filter(order_number=o.pk,kind="deleted",order__isnull=True).exists())
        o=self.create();self.act(o,"reserve")
        self.assertEqual(self.client.delete(f"/api/orders/{o.pk}/").status_code,400)
        self.refresh(o,7,"reserved")

    def test_07_get_persisted_after_new_session(self):
        o=self.create();self.act(o,"reserve")
        self.client.logout(); self.client.force_login(self.owner)
        self.assertEqual(self.client.get(f"/api/orders/{o.pk}/").data["status"],"reserved")
        self.refresh(o,7,"reserved")

    def test_08_two_server_filters(self):
        office=self.create();lab=self.create(material=self.gloves)
        self.act(office,"reserve")
        self.assertEqual([x["id"] for x in self.client.get("/api/orders/?status=reserved&category=office").data],[office.pk])
        self.assertEqual([x["id"] for x in self.client.get("/api/orders/?status=draft&category=lab").data],[lab.pk])
        self.assertEqual(self.client.get("/api/orders/?status=wrong").status_code,400)

    def test_09_insufficient_stock(self):
        o=self.create(quantity=11)
        self.assertEqual(self.act(o,"reserve").status_code,400);self.refresh(o,10,"draft")
        self.assertEqual(o.events.count(),1)

    def test_10_cancel_returns_stock(self):
        o=self.create();self.act(o,"reserve")
        self.assertEqual(self.act(o,"cancel").status_code,200);self.refresh(o,10,"cancelled")
        self.assertEqual(self.act(o,"cancel").status_code,400);self.refresh(o,10,"cancelled")

    def test_11_patch_validation_and_owner_status_protection(self):
        o=self.create()
        url=f"/api/orders/{o.pk}/"
        self.assertEqual(self.client.patch(url,{"quantity":4},format="json").status_code,200)
        o.refresh_from_db(); self.assertEqual(o.quantity,4);self.assertEqual(o.events.count(),2)
        for payload in [{"quantity":0},{"status":"issued"},{"owner":self.other.pk},{"material":999999}]:
            self.assertEqual(self.client.patch(url,payload,format="json").status_code,400)
        self.act(o,"reserve")
        self.assertEqual(self.client.patch(url,{"quantity":1},format="json").status_code,400)

    def test_12_anonymous_access(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/orders/").status_code,403)

class DeploymentTests(APITestCase):
    def test_healthz_public(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_categories_from_database(self):
        user = get_user_model().objects.create_user(username="test")
        Material.objects.create(name="Бумага", sku="CAT-1", category="office", available=5)
        self.assertEqual(self.client.get("/api/categories/").status_code, 403)
        self.client.force_login(user)
        self.assertEqual(self.client.get("/api/categories/").json(), [{"code": "office", "name": dict(Material.Category.choices)["office"]}])
        Material.objects.create(name="Перчатки", sku="CAT-2", category="lab", available=8)
        self.assertEqual({r["code"] for r in self.client.get("/api/categories/").json()}, {"office", "lab"})

    def test_invalid_host_rejected(self):
        self.assertEqual(self.client.get("/healthz/", HTTP_HOST="invalid.example").status_code, 400)
