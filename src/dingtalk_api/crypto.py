# -*- coding: utf-8 -*-
"""钉钉事件回调加解密（AES-256-CBC + SHA1 签名）

参考钉钉开放平台事件订阅加解密规范：
- 明文 = 16字节随机串 + 4字节消息长度(网络字节序) + 消息体 + appId
- 密钥 = base64_decode(aes_key + "=")，长度 32 字节（AES-256）
- IV   = 密钥前 16 字节
- 签名 = sha1( sort([token, timestamp, nonce, encrypt]) 拼接 )
"""
import base64
import hashlib
import os
import struct

from Crypto.Cipher import AES


class DingTalkCrypto:
    """钉钉回调加解密工具"""

    def __init__(self, token: str, aes_key: str, app_id: str):
        self.token = token
        self.app_id = app_id
        # aes_key 为 43 位 base64 字符串，解码得到 32 字节密钥（AES-256）
        key_str = (aes_key or "").strip()
        key_str += "=" * (-len(key_str) % 4)  # 自动补齐 base64 填充
        try:
            self.key = base64.b64decode(key_str)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"aes_key 不是合法的 base64 字符串: {e}") from e

        if len(self.key) != 32:
            raise ValueError(
                f"aes_key 解码后应为 32 字节，当前 aes_key 为 {len(aes_key)} 位、"
                f"解码得到 {len(self.key)} 字节。钉钉标准 aes_key 为 43 位，"
                f"请核对是否完整（可能少复制了 1 个字符）。"
            )
        self.iv = self.key[:16]

    # ===== 签名 =====
    def verify_signature(self, signature: str, timestamp: str, nonce: str, encrypt: str) -> bool:
        """校验签名"""
        expected = self._signature(timestamp, nonce, encrypt)
        return expected == signature

    def _signature(self, timestamp: str, nonce: str, encrypt: str) -> str:
        sort_list = sorted([self.token, str(timestamp), str(nonce), str(encrypt)])
        return hashlib.sha1("".join(sort_list).encode("utf-8")).hexdigest()

    # ===== 解密 =====
    def decrypt(self, encrypt_text: str) -> str:
        """解密回调消息，返回明文消息体（不含 appId）"""
        cipher = AES.new(self.key, AES.MODE_CBC, self.iv)
        plaintext = cipher.decrypt(base64.b64decode(encrypt_text))

        # 去除 PKCS7 填充
        pad = plaintext[-1]
        plaintext = plaintext[:-pad]

        # 解析: random(16) + msg_len(4) + msg + appId
        msg_len = struct.unpack(">I", plaintext[16:20])[0]
        msg = plaintext[20:20 + msg_len].decode("utf-8")
        return msg

    # ===== 加密（用于 URL 验证应答等场景） =====
    def encrypt(self, text: str) -> str:
        """加密明文消息"""
        msg = text.encode("utf-8")
        random_str = os.urandom(16)
        msg_len = struct.pack(">I", len(msg))
        plaintext = random_str + msg_len + msg + self.app_id.encode("utf-8")

        # PKCS7 填充到 16 字节倍数
        pad = 16 - (len(plaintext) % 16)
        plaintext += bytes([pad] * pad)

        cipher = AES.new(self.key, AES.MODE_CBC, self.iv)
        ciphertext = cipher.encrypt(plaintext)
        return base64.b64encode(ciphertext).decode("utf-8")
