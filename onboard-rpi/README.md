# onboard-rpi
Contains all of the code for the car's onboard Raspberry Pi.

## CAN-to-UART bridge

`can_uart.py` forwards each received CAN frame to UART as one compact,
newline-delimited JSON object. It is receive-only; UART data is never
transmitted onto CAN. The bridge forwards raw frame IDs and payload bytes and
does not interpret battery signals, so decode them using the battery system's
CAN documentation or DBC file.

Example on a Raspberry Pi with SocketCAN configured as `can0` and UART exposed
as `/dev/serial0`:

```sh
python3 can_uart.py --can-interface socketcan --can-channel can0 \
  --uart-device /dev/serial0 --baudrate 115200
```

Configure and bring up the SocketCAN interface separately for the bus's actual
bitrate (for example, `sudo ip link set can0 type can bitrate 250000` followed
by `sudo ip link set can0 up`). Use `--can-bitrate` only with python-can
interfaces that configure bitrate themselves.

Each UART line has this shape:

```json
{"id":256,"extended":false,"remote":false,"error":false,"data":"010203","timestamp":1234567890.0}
```

`data` is hexadecimal, and `timestamp` is the timestamp supplied by
python-can. Choose the UART device and baud rate to match the connected
receiver.
