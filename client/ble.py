"""BLE transport kept separate from protocol and archive logic."""
import asyncio
from contextlib import asynccontextmanager
from .protocol import SERVICE, CONTROL, Session, ProtocolError


async def scan(timeout=5):
    from bleak import BleakScanner

    found = await BleakScanner.discover(timeout=timeout, return_adv=True, service_uuids=[SERVICE])
    return sorted(
        ((dev, adv) for dev, adv in found.values() if SERVICE in adv.service_uuids),
        key=lambda x: x[1].rssi,
        reverse=True,
    )


class Transport:
    def __init__(self, link, char):
        self.link = link
        self.char = char

    async def read(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 30
        while loop.time() < deadline:
            data = await self.link.read_gatt_char(self.char, use_cached=False)
            if data and data != b"\x00":
                return bytes(data)
            await asyncio.sleep(0.035)
        raise TimeoutError("设备未完成请求，请断开重连并核对状态")

    async def exchange(self, frame):
        await self.link.write_gatt_char(self.char, bytearray(frame), response=True)
        return await self.read()


@asynccontextmanager
async def connection(key, address=None, small_mtu=False):
    from bleak import BleakClient

    devices = await scan()
    matches = [d for d, a in devices if not address or d.address.lower() == address.lower()]
    if not matches:
        raise ProtocolError("没有看到通行证，请短按右键后重试，关闭其他蓝牙连接")
    if len(matches) != 1:
        raise ProtocolError("附近多台设备在配对，用 scan 查看后指定 --address")
    async with BleakClient(matches[0], timeout=45, services=[SERVICE]) as link:
        char = link.services.get_characteristic(CONTROL)
        if not char:
            raise ProtocolError("控制特征不可用")
        transport = Transport(link, char)
        hello = await transport.read()
        mtu = 20 if small_mtu else min(244, max(20, link.mtu_size - 3))
        yield Session(hello, key, transport.exchange, mtu)
