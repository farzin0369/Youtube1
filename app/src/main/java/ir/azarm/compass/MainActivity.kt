package ir.azarm.compass

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.*
import android.hardware.*
import android.hardware.GeomagneticField
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import android.os.Looper
import android.view.Surface
import android.view.View
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView
import android.view.Gravity
import kotlin.math.*

class MainActivity : Activity(), SensorEventListener {
    private val targetLat = 28.018381
    private val targetLon = 56.221052
    private lateinit var sensors: SensorManager
    private lateinit var locations: LocationManager
    private lateinit var dial: CompassView
    private lateinit var bearingView: TextView
    private lateinit var distanceView: TextView
    private lateinit var gpsView: TextView
    private lateinit var sensorView: TextView
    private lateinit var mapView: WebView
    private var mapReady = false
    private var magneticAzimuth = 0f
    private var trueAzimuth = 0f
    private var bearing = 0f
    private var declination = 0f
    private var sensorAccuracy = SensorManager.SENSOR_STATUS_UNRELIABLE
    private var currentLocation: Location? = null
    private var hasHeading = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        sensors = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        locations = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        window.statusBarColor = Color.rgb(8, 13, 18)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(18, 20, 18, 16)
            setBackgroundColor(Color.rgb(8, 13, 18))
        }
        fun label(value: String, size: Float, color: Int = Color.WHITE) =
            TextView(this).apply { text = value; textSize = size; setTextColor(color); gravity = Gravity.CENTER }
        root.addView(label("قبله‌نمای مکه ایران", 27f, Color.rgb(224, 190, 104)))
        root.addView(label("قطب‌نمای مقصد ثابت", 14f, Color.LTGRAY))
        dial = CompassView(this)
        root.addView(dial, LinearLayout.LayoutParams(-1, 0, 1f))
        mapView = WebView(this).apply {
            setBackgroundColor(Color.rgb(8, 13, 18))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(view: WebView?, url: String?) {
                    mapReady = true
                    currentLocation?.let { updateMap(it) }
                }
            }
            loadDataWithBaseURL("https://openstreetmap.org", mapHtml(), "text/html", "UTF-8", null)
        }
        root.addView(mapView, LinearLayout.LayoutParams(-1, dp(245)))
        bearingView = label("جهت مقصد: در انتظار GPS", 18f)
        distanceView = label("فاصله تا مقصد: —", 17f, Color.rgb(224, 190, 104))
        gpsView = label("موقعیت فعلی: در حال دریافت…", 13f, Color.LTGRAY)
        sensorView = label("وضعیت قطب‌نما: در حال بررسی حسگر…", 13f, Color.LTGRAY)
        root.addView(bearingView)
        root.addView(distanceView)
        root.addView(gpsView)
        root.addView(sensorView)
        root.addView(label("مقصد: 28.018381° N, 56.221052° E", 12f, Color.LTGRAY))
        setContentView(root)
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) startGps()
        else requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), 7)
    }

    override fun onResume() {
        super.onResume()
        val rotation = sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
        if (rotation != null) {
            sensors.registerListener(this, rotation, SensorManager.SENSOR_DELAY_GAME)
        } else {
            val accel = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
            val magnetic = sensors.getDefaultSensor(Sensor.TYPE_MAGNETIC_FIELD)
            if (accel != null && magnetic != null) {
                sensors.registerListener(this, accel, SensorManager.SENSOR_DELAY_GAME)
                sensors.registerListener(this, magnetic, SensorManager.SENSOR_DELAY_GAME)
            } else {
                sensorView.text = "قطب‌نما: حسگر جهت‌یابی در این گوشی موجود نیست."
            }
        }
    }

    override fun onPause() {
        super.onPause()
        sensors.unregisterListener(this)
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {
        if (sensor?.type == Sensor.TYPE_ROTATION_VECTOR || sensor?.type == Sensor.TYPE_MAGNETIC_FIELD) {
            sensorAccuracy = accuracy
            updateSensorStatus()
        }
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (event.sensor.type == Sensor.TYPE_ROTATION_VECTOR) {
            val matrix = FloatArray(9)
            SensorManager.getRotationMatrixFromVector(matrix, event.values)
            updateHeadingFromMatrix(matrix)
        }
    }

    private fun updateHeadingFromMatrix(input: FloatArray) {
        val remapped = FloatArray(9)
        val rotation = windowManager.defaultDisplay.rotation
        val xAxis: Int
        val yAxis: Int
        when (rotation) {
            Surface.ROTATION_90 -> { xAxis = SensorManager.AXIS_Y; yAxis = SensorManager.AXIS_MINUS_X }
            Surface.ROTATION_180 -> { xAxis = SensorManager.AXIS_MINUS_X; yAxis = SensorManager.AXIS_MINUS_Y }
            Surface.ROTATION_270 -> { xAxis = SensorManager.AXIS_MINUS_Y; yAxis = SensorManager.AXIS_X }
            else -> { xAxis = SensorManager.AXIS_X; yAxis = SensorManager.AXIS_Y }
        }
        if (!SensorManager.remapCoordinateSystem(input, xAxis, yAxis, remapped)) return
        val orientation = FloatArray(3)
        SensorManager.getOrientation(remapped, orientation)
        val raw = ((Math.toDegrees(orientation[0].toDouble()) + 360.0) % 360.0).toFloat()
        magneticAzimuth = smoothAngle(magneticAzimuth, raw, hasHeading)
        hasHeading = true
        trueAzimuth = (magneticAzimuth + declination + 360f) % 360f
        updateSensorStatus()
        dial.invalidate()
    }

    private fun smoothAngle(previous: Float, next: Float, initialized: Boolean): Float {
        if (!initialized) return next
        val delta = ((next - previous + 540f) % 360f) - 180f
        return (previous + delta * 0.22f + 360f) % 360f
    }

    private fun updateSensorStatus() {
        sensorView.text = when (sensorAccuracy) {
            SensorManager.SENSOR_STATUS_ACCURACY_HIGH -> "وضعیت قطب‌نما: خوب | اصلاح شمال جغرافیایی فعال"
            SensorManager.SENSOR_STATUS_ACCURACY_MEDIUM -> "وضعیت قطب‌نما: متوسط | گوشی را از آهن و آهنربا دور کنید."
            SensorManager.SENSOR_STATUS_ACCURACY_LOW -> "وضعیت قطب‌نما: ضعیف | گوشی را با حرکت عدد ۸ کالیبره کنید."
            else -> "وضعیت قطب‌نما: نامطمئن | کالیبراسیون و دوری از میدان مغناطیسی لازم است."
        }
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        if (code == 7 && results.isNotEmpty() && results[0] == PackageManager.PERMISSION_GRANTED) startGps()
        else gpsView.text = "برای نمایش جهت، مجوز مکان دقیق لازم است."
    }

    @Suppress("MissingPermission")
    private fun startGps() {
        try {
            val listener = object : LocationListener {
                override fun onLocationChanged(location: Location) {
                    val previous = currentLocation
                    val isBetter = previous == null ||
                        location.accuracy < previous.accuracy ||
                        location.elapsedRealtimeNanos - previous.elapsedRealtimeNanos > 20_000_000_000L
                    if (!isBetter) return
                    currentLocation = location
                    declination = GeomagneticField(
                        location.latitude.toFloat(),
                        location.longitude.toFloat(),
                        location.altitude.toFloat(),
                        System.currentTimeMillis()
                    ).declination
                    trueAzimuth = (magneticAzimuth + declination + 360f) % 360f
                    bearing = bearingTo(location.latitude, location.longitude, targetLat, targetLon)
                    val distance = FloatArray(1)
                    Location.distanceBetween(location.latitude, location.longitude, targetLat, targetLon, distance)
                    bearingView.text = "جهت مقصد: ${bearing.roundToInt()}°"
                    distanceView.text = "فاصله تا مقصد: ${"%.2f".format(distance[0] / 1000f)} کیلومتر"
                    val ageSeconds = ((System.currentTimeMillis() - location.time).coerceAtLeast(0L) / 1000L)
                    val providerName = if (location.provider == LocationManager.GPS_PROVIDER) "GPS" else "شبکه"
                    gpsView.text = "موقعیت: ${"%.5f".format(location.latitude)}, ${"%.5f".format(location.longitude)} | دقت ${location.accuracy.roundToInt()}متر | ${providerName} | ${ageSeconds}ثانیه"
                    dial.invalidate()
                    updateMap(location)
                }
                override fun onProviderEnabled(provider: String) {}
                override fun onProviderDisabled(provider: String) {
                    gpsView.text = "موقعیت‌یابی خاموش است."
                }
            }
            if (locations.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
                locations.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000L, 0f, listener, Looper.getMainLooper())
                locations.getLastKnownLocation(LocationManager.GPS_PROVIDER)?.let { listener.onLocationChanged(it) }
            }
            if (locations.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                locations.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 3000L, 0f, listener, Looper.getMainLooper())
                if (currentLocation == null) locations.getLastKnownLocation(LocationManager.NETWORK_PROVIDER)?.let { listener.onLocationChanged(it) }
            }
        } catch (_: Exception) {
            gpsView.text = "GPS در دسترس نیست؛ مکان دقیق را روشن کنید."
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).roundToInt()

    private fun updateMap(location: Location) {
        if (!mapReady) return
        val lat = location.latitude
        val lon = location.longitude
        mapView.evaluateJavascript("updateMap(" + lat + "," + lon + "," + location.accuracy + ");", null)
    }

    private fun mapHtml(): String = """
        <!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
        <style>
          html,body,#map{height:100%;width:100%;margin:0;background:#101b23}
          .target-icon{font-size:28px;text-align:center;line-height:36px;text-shadow:0 1px 4px #000}
          .current-icon{width:16px;height:16px;border-radius:50%;background:#2589ff;border:3px solid white;box-shadow:0 0 8px #000}
          .leaflet-popup-content-wrapper{background:#111d25;color:#fff;border:1px solid #c6a45e}
          .leaflet-popup-tip{background:#111d25}
          .leaflet-control-attribution{font-size:8px}
        </style></head><body><div id="map"></div>
        <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
        <script>
          const target=[28.018381,56.221052];
          const map=L.map('map',{zoomControl:true}).setView(target,5);
          L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{
            maxZoom:19,attribution:'© OpenStreetMap contributors'
          }).addTo(map);
          const targetIcon=L.divIcon({className:'',html:'<div class="target-icon">🕋</div>',iconSize:[36,40],iconAnchor:[18,35]});
          const currentIcon=L.divIcon({className:'',html:'<div class="current-icon"></div>',iconSize:[22,22],iconAnchor:[11,11]});
          const targetMarker=L.marker(target,{icon:targetIcon}).addTo(map).bindPopup('نقطه مقصد ثابت<br>28.018381, 56.221052');
          let currentMarker=null, route=null, accuracyCircle=null;
          function updateMap(lat,lon,accuracy){
            const here=[lat,lon];
            if(currentMarker) map.removeLayer(currentMarker);
            if(route) map.removeLayer(route);
            if(accuracyCircle) map.removeLayer(accuracyCircle);
            currentMarker=L.marker(here,{icon:currentIcon}).addTo(map).bindPopup('موقعیت فعلی گوشی<br>دقت GPS: '+Math.round(accuracy)+' متر');
            route=L.polyline([here,target],{color:'#e33b36',weight:4,opacity:.95,dashArray:'8 6'}).addTo(map);
            accuracyCircle=L.circle(here,{radius:Math.max(accuracy,1),color:'#2589ff',weight:1,fillOpacity:.08}).addTo(map);
            map.fitBounds(L.latLngBounds([here,target]),{padding:[24,24],maxZoom:13});
          }
        </script></body></html>
    """.trimIndent()

    private fun bearingTo(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Float {
        val p1 = Math.toRadians(lat1)
        val p2 = Math.toRadians(lat2)
        val deltaLon = Math.toRadians(lon2 - lon1)
        val y = sin(deltaLon) * cos(p2)
        val x = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(deltaLon)
        return ((Math.toDegrees(atan2(y, x)) + 360.0) % 360.0).toFloat()
    }

    inner class CompassView(context: Context) : View(context) {
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        override fun onDraw(canvas: Canvas) {
            super.onDraw(canvas)
            val x = width / 2f
            val y = height / 2f
            val radius = min(width, height) * .42f
            paint.color = Color.rgb(18, 27, 35)
            paint.style = Paint.Style.FILL
            canvas.drawCircle(x, y, radius + 12, paint)
            paint.color = Color.rgb(190, 157, 83)
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = 3f
            canvas.drawCircle(x, y, radius, paint)
            canvas.save()
            canvas.rotate(-trueAzimuth, x, y)
            for (i in 0 until 72) {
                val angle = Math.toRadians(i * 5.0 - 90)
                val major = i % 6 == 0
                paint.color = if (major) Color.rgb(230, 204, 145) else Color.GRAY
                paint.strokeWidth = if (major) 2.5f else 1f
                val inner = radius - if (major) 22f else 11f
                canvas.drawLine(
                    x + cos(angle).toFloat() * inner,
                    y + sin(angle).toFloat() * inner,
                    x + cos(angle).toFloat() * (radius - 3),
                    y + sin(angle).toFloat() * (radius - 3),
                    paint
                )
            }
            val labels = arrayOf("شمال", "شرق", "جنوب", "غرب")
            for (i in 0..3) {
                val angle = Math.toRadians(i * 90.0 - 90)
                paint.style = Paint.Style.FILL
                paint.textSize = 18f
                paint.typeface = Typeface.DEFAULT_BOLD
                paint.textAlign = Paint.Align.CENTER
                paint.color = if (i == 0) Color.RED else Color.WHITE
                canvas.drawText(labels[i], x + cos(angle).toFloat() * (radius - 42), y + sin(angle).toFloat() * (radius - 42) + 7, paint)
            }
            canvas.restore()
            canvas.save()
            canvas.rotate(bearing - trueAzimuth, x, y)
            val arrow = Path().apply {
                moveTo(x, y - radius * .70f)
                lineTo(x - 13, y + 8)
                lineTo(x + 13, y + 8)
                close()
            }
            paint.color = Color.rgb(235, 48, 45)
            paint.style = Paint.Style.FILL
            canvas.drawPath(arrow, paint)
            canvas.restore()
            paint.color = Color.rgb(240, 190, 70)
            canvas.drawCircle(x, y, 9f, paint)
            paint.color = Color.WHITE
            paint.textSize = 14f
            paint.textAlign = Paint.Align.CENTER
            canvas.drawText("عقربه قرمز = مقصد", x, y + radius + 34, paint)
        }
    }
}
