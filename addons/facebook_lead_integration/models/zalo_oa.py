from odoo import models, fields
import requests
import json

class ZaloOA(models.Model):
    _name = "zalo.oa"
    _description = "Zalo OA API Handler"

    zalo_access_token = fields.Char(default="YOUR_ZALO_OA_ACCESS_TOKEN")

    def send_welcome_message(self, phone, name):
        url = "https://openapi.zalo.me/v3.0/oa/message/cs"
        
        headers = {
            "Content-Type": "application/json",
            "access_token": self.zalo_access_token,
        }

        data = {
            "recipient": {"phone": phone},
            "message": {"text": f"Xin chào {name}, cảm ơn bạn đã để lại thông tin!"},
        }

        return requests.post(url, headers=headers, data=json.dumps(data))
