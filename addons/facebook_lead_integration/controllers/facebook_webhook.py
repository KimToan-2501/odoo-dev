import json
import hmac
import hashlib
import logging
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

class FacebookLeadWebhook(http.Controller):

    # GET: Verify Webhook (Facebook yêu cầu)
    @http.route('/facebook/lead/webhook', type='http', auth="public", methods=['GET'], csrf=False)
    def verify_webhook(self, **kwargs):
        mode = kwargs.get('hub.mode')
        token = kwargs.get('hub.verify_token')
        challenge = kwargs.get('hub.challenge')

        # Thay bằng verify token bạn đặt ở FB App
        VERIFY_TOKEN = "MY_SECRET_FB_VERIFY_TOKEN_123"
        
        if mode == "subscribe" and token == VERIFY_TOKEN:
            _logger.info("Webhook verified successfully!")
            # Return raw challenge as plain text (Facebook expects the challenge string)
            resp = request.make_response(str(challenge) or "")
            resp.headers['Content-Type'] = 'text/plain'
            resp.status_code = 200
            return resp
        else:
            _logger.warning("Webhook verification failed.")
            return request.make_response('Forbidden', 403)

    # POST: Nhận Lead từ Facebook
    @http.route('/facebook/lead/webhook', type='json', auth="public", methods=['POST'], csrf=False)
    def facebook_webhook(self, **kwargs):
        try:
            data = request.jsonrequest
            _logger.info(f"Received webhook: {json.dumps(data)}")

            # Optional: check signature if app secret is configured in system parameters
            app_secret = request.env['ir.config_parameter'].sudo().get_param('facebook_lead_integration.app_secret')
            if app_secret:
                signature = request.httprequest.headers.get('X-Hub-Signature') or request.httprequest.headers.get('X-Hub-Signature-256')
                if not self._verify_signature(request.httprequest.data or b"", signature, app_secret):
                    _logger.warning('Webhook signature verification failed')
                    return request.make_response('Unauthorized', 401)

            if not data.get("entry"):
                return "No entry"

            for entry in data["entry"]:
                for change in entry.get("changes", []):
                    value = change.get("value", {})
                    if change.get("field") != "leadgen":
                        continue

                    lead_id = value.get("leadgen_id")
                    full_name = value.get("full_name")
                    phone = value.get("phone_number")
                    form_id = value.get("form_id")
                    form_name = value.get("form_name", "Unknown Form")
                    created_time = value.get("created_time")

                    # Basic normalization
                    if phone:
                        phone = str(phone).strip()
                    if not phone:
                        _logger.warning(f"Lead {lead_id} has no phone number.")
                        continue

                    # Tạo Lead trong Odoo (tìm theo số điện thoại đã chuẩn hóa)
                    lead_env = request.env['crm.lead'].sudo()
                    lead = lead_env.search([('phone', '=', phone)], limit=1)
                    if not lead:
                        # Resolve source properly and pass an integer id (or False)
                        source = request.env.ref('crm.crm_source_facebook', raise_if_not_found=False)
                        if not source:
                            source = request.env['utm.source'].sudo().search([('name', '=', 'Facebook')], limit=1)
                        source_id = source.id if source else False

                        description = (
                            "Nguồn: Facebook Lead Ads\n"
                            f"Form ID: {form_id}\n"
                            f"Form Name: {form_name}\n"
                            f"Lead ID: {lead_id}\n"
                            f"Thời gian: {created_time}"
                        )

                        lead = lead_env.create({
                            'name': full_name or f"Lead từ FB Form {form_id}",
                            'phone': phone,
                            'description': description,
                            'source_id': source_id,
                        })
                        _logger.info(f"Created CRM Lead: {lead.id} - {full_name} - {phone}")
                    else:
                        _logger.info(f"Lead already exists: {lead.id}")

                    # Gửi tin nhắn Zalo OA
                    request.env['zalo.oa'].sudo().send_welcome_message(phone, full_name or "bạn")

            return "OK"

        except Exception as e:
            _logger.error(f"Webhook error: {str(e)}")
            return "Error", 500

    # Optional: Xác minh chữ ký
    def _verify_signature(self, payload, signature, app_secret):
        if not signature:
            return False
        expected = "sha1=" + hmac.new(app_secret.encode(), payload, hashlib.sha1).hexdigest()
        return hmac.compare_digest(expected, signature)