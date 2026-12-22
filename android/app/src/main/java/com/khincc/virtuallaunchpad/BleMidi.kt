package com.khincc.virtuallaunchpad

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothGattServer
import android.bluetooth.BluetoothGattServerCallback
import android.bluetooth.BluetoothGattService
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.AdvertiseCallback
import android.bluetooth.le.AdvertiseData
import android.bluetooth.le.AdvertiseSettings
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import java.util.UUID

// HP sebagai perangkat BLE MIDI. macOS menampilkannya sebagai input MIDI (Audio MIDI Setup → Bluetooth).
// Format UUID dan paket mengikuti spesifikasi BLE MIDI.
class BleMidi(private val context: Context, private val onStatus: (String) -> Unit) {

    companion object {
        val SERVICE_UUID: UUID = UUID.fromString("03B80E5A-EDE8-4B33-A751-6CE34EC4C700")
        val MIDI_CHAR_UUID: UUID = UUID.fromString("7772E5DB-3868-4112-A1A9-F2669D106BF3")
        val CCCD_UUID: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
    }

    private val main = Handler(Looper.getMainLooper())
    private var gattServer: BluetoothGattServer? = null
    private var midiChar: BluetoothGattCharacteristic? = null
    private var advertiser: android.bluetooth.le.BluetoothLeAdvertiser? = null

    // Mac yang sudah mengaktifkan notifikasi (menulis CCCD). Hanya ini yang menerima pesan.
    @Volatile
    private var subscribers: Set<BluetoothDevice> = emptySet()

    val hasSubscriber: Boolean get() = subscribers.isNotEmpty()

    @SuppressLint("MissingPermission")
    fun start() {
        val manager = context.getSystemService(BluetoothManager::class.java)
        val adapter = manager?.adapter
        if (adapter == null || !adapter.isEnabled) {
            onStatus("Bluetooth HP belum aktif")
            return
        }

        val server = manager.openGattServer(context, gattCallback)
        if (server == null) {
            onStatus("Gagal membuka GATT server")
            return
        }
        gattServer = server

        val characteristic = BluetoothGattCharacteristic(
            MIDI_CHAR_UUID,
            BluetoothGattCharacteristic.PROPERTY_READ or
                BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE or
                BluetoothGattCharacteristic.PROPERTY_NOTIFY,
            BluetoothGattCharacteristic.PERMISSION_READ or BluetoothGattCharacteristic.PERMISSION_WRITE
        )
        characteristic.addDescriptor(
            BluetoothGattDescriptor(
                CCCD_UUID,
                BluetoothGattDescriptor.PERMISSION_READ or BluetoothGattDescriptor.PERMISSION_WRITE
            )
        )
        midiChar = characteristic

        val service = BluetoothGattService(SERVICE_UUID, BluetoothGattService.SERVICE_TYPE_PRIMARY)
        service.addCharacteristic(characteristic)
        // Iklan dimulai setelah service selesai ditambahkan (lihat onServiceAdded)
        server.addService(service)
    }

    @SuppressLint("MissingPermission")
    fun stop() {
        advertiser?.stopAdvertising(advertiseCallback)
        gattServer?.close()
        gattServer = null
        subscribers = emptySet()
    }

    // Dipanggil dari WebView. Pesan dikirim di main thread; hasilnya true jika ada Mac yang tersambung.
    fun sendNote(note: Int, velocity: Int, channel: Int, durationMs: Long): Boolean {
        if (!hasSubscriber) return false
        main.post {
            val ch = midiChar ?: return@post
            notify(ch, midiPacket(0x90 or channel, note, velocity))
            main.postDelayed({ notify(ch, midiPacket(0x80 or channel, note, 0)) }, durationMs)
        }
        return true
    }

    // Paket BLE MIDI: header (0x80), timestamp (0x80), lalu pesan MIDI
    private fun midiPacket(status: Int, data1: Int, data2: Int): ByteArray =
        byteArrayOf(0x80.toByte(), 0x80.toByte(), status.toByte(), data1.toByte(), data2.toByte())

    @SuppressLint("MissingPermission")
    private fun notify(ch: BluetoothGattCharacteristic, value: ByteArray) {
        val server = gattServer ?: return
        for (device in subscribers) {
            if (Build.VERSION.SDK_INT >= 33) {
                server.notifyCharacteristicChanged(device, ch, false, value)
            } else {
                @Suppress("DEPRECATION")
                ch.value = value
                @Suppress("DEPRECATION")
                server.notifyCharacteristicChanged(device, ch, false)
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun startAdvertising() {
        val adapter = context.getSystemService(BluetoothManager::class.java).adapter
        val adv = adapter.bluetoothLeAdvertiser
        if (adv == null) {
            onStatus("Perangkat ini tidak mendukung BLE advertising")
            return
        }
        advertiser = adv

        val settings = AdvertiseSettings.Builder()
            .setAdvertiseMode(AdvertiseSettings.ADVERTISE_MODE_LOW_LATENCY)
            .setConnectable(true)
            .setTxPowerLevel(AdvertiseSettings.ADVERTISE_TX_POWER_HIGH)
            .build()
        // Hanya UUID service. Nama perangkat tidak dimasukkan karena nama HP sering melebihi batas 31 byte
        // (error ADVERTISE_FAILED_DATA_TOO_LARGE). macOS membaca nama dari Bluetooth HP sendiri.
        val data = AdvertiseData.Builder()
            .addServiceUuid(ParcelUuid(SERVICE_UUID))
            .setIncludeDeviceName(false)
            .build()
        adv.startAdvertising(settings, data, advertiseCallback)
    }

    private val advertiseCallback = object : AdvertiseCallback() {
        override fun onStartSuccess(settingsInEffect: AdvertiseSettings?) {
            onStatus("Bluetooth MIDI aktif. Di Mac: Audio MIDI Setup → Bluetooth")
        }

        override fun onStartFailure(errorCode: Int) {
            onStatus("Bluetooth MIDI gagal dimulai (kode $errorCode)")
        }
    }

    private val gattCallback = object : BluetoothGattServerCallback() {
        override fun onServiceAdded(status: Int, service: BluetoothGattService) {
            if (status == BluetoothGatt.GATT_SUCCESS) {
                main.post { startAdvertising() }
            } else {
                onStatus("Gagal menambah service BLE (status $status)")
            }
        }

        override fun onConnectionStateChange(device: BluetoothDevice, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                subscribers = subscribers - device
                onStatus("Mac terputus dari Bluetooth MIDI")
            } else if (newState == BluetoothProfile.STATE_CONNECTED) {
                onStatus("Mac tersambung. Tunggu sebentar sampai notifikasi aktif")
            }
        }

        override fun onDescriptorWriteRequest(
            device: BluetoothDevice,
            requestId: Int,
            descriptor: BluetoothGattDescriptor,
            preparedWrite: Boolean,
            responseNeeded: Boolean,
            offset: Int,
            value: ByteArray
        ) {
            if (descriptor.uuid == CCCD_UUID) {
                subscribers = if (value.contentEquals(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)) {
                    subscribers + device
                } else {
                    subscribers - device
                }
                if (hasSubscriber) onStatus("Mac siap menerima MIDI")
            }
            if (responseNeeded) {
                gattServer?.sendResponse(device, requestId, BluetoothGatt.GATT_SUCCESS, offset, value)
            }
        }

        override fun onCharacteristicReadRequest(
            device: BluetoothDevice,
            requestId: Int,
            offset: Int,
            characteristic: BluetoothGattCharacteristic
        ) {
            gattServer?.sendResponse(device, requestId, BluetoothGatt.GATT_SUCCESS, offset, ByteArray(0))
        }

        override fun onCharacteristicWriteRequest(
            device: BluetoothDevice,
            requestId: Int,
            characteristic: BluetoothGattCharacteristic,
            preparedWrite: Boolean,
            responseNeeded: Boolean,
            offset: Int,
            value: ByteArray
        ) {
            // Launchpad hanya mengirim MIDI, pesan masuk dari Mac diabaikan
        }
    }
}
