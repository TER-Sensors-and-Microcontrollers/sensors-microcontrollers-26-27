import serial

PORT = "COM4"

ser = serial.Serial(PORT, 115200, timeout=1)
ser.reset_input_buffer()

while True:
    frame = ser.read(12)
    if len(frame) < 12:
        print("Nothing received")
        continue
    if frame[-1] != 0x0A:
        print("Out of sync, skipping")
        ser.readline()
        continue
    can_id = (frame[0] << 8) | frame[1]
    mm = (frame[3] << 8) | frame[4]
    print(f"ID {can_id}: {mm / 10:.1f} cm")