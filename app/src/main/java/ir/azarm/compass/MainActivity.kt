package ir.azarm.compass

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.*
import android.graphics.drawable.BitmapDrawable
import android.hardware.*
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.BoundingBox
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.CopyrightOverlay
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.Polyline
import kotlin.math.*

class MainActivity : Activity(), SensorEventListener {
    private val targetLat = 21.422487
    private val targetLon = 39.826206
    private lateinit var sensors: SensorManager
    private lateinit var locations: LocationManager
    private lateinit var dial: CompassView
    private lateinit var bearingView: TextView
    private lateinit var distanceView: TextView
    private lateinit var gpsView: TextView
    private lateinit var contentFrame: FrameLayout
    private lateinit var compassPanel: LinearLayout
    private lateinit var mapView: MapView
    private lateinit var locationMarker: Marker
    private lateinit var targetMarker: Marker
    private lateinit var qiblaLine: Polyline
    private lateinit var mapInfoView: TextView
    private var azimuth = 0f
    private var bearing = 0f
    private var currentLat = 0.0
    private var currentLon = 0.0
    private var located = false
    private var mapInitialized = false
    private var currentMode = "compass"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Configuration.getInstance().userAgentValue = packageName
        sensors = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        locations = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        window.statusBarColor = Color.rgb(8,13,18)
        window.navigationBarColor = Color.rgb(8,13,18)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(14, 18, 14, 12)
            setBackgroundColor(Color.rgb(8,13,18))
        }
        fun label(value: String, size: Float, color: Int = Color.WHITE) =
            TextView(this).apply { text=value; textSize=size; setTextColor(color); gravity=Gravity.CENTER }

        root.addView(label("قبله‌نمای مکه ایران", 25f, Color.rgb(224,190,104)))
        root.addView(label("قطب‌نمای مغناطیسی + نقشه زنده GPS", 13f, Color.LTGRAY))

        val modes = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setPadding(0, 12, 0, 10)
        }
        val compassButton = modeButton("قطب‌نما")
        val mapButton = modeButton("نقشه GPS")
        modes.addView(compassButton, LinearLayout.LayoutParams(0, 48, 1f).apply { marginEnd=6 })
        modes.addView(mapButton, LinearLayout.LayoutParams(0, 48, 1f).apply { marginStart=6 })
        root.addView(modes)

        contentFrame = FrameLayout(this)
        root.addView(contentFrame, LinearLayout.LayoutParams(-1, 0, 1f))

        compassPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
        }
        dial = CompassView(this)
        compassPanel.addView(dial, LinearLayout.LayoutParams(-1, 0, 1f))
        bearingView = label("جهت مقصد: در انتظار GPS", 18f)
        distanceView = label("فاصله تا مقصد: —", 17f, Color.rgb(224,190,104))
        gpsView = label("موقعیت فعلی: در حال دریافت…", 12f, Color.LTGRAY)
        compassPanel.addView(bearingView)
        compassPanel.addView(distanceView)
        compassPanel.addView(gpsView)
        compassPanel.addView(label("مقصد ثابت: کعبه مکرمه", 11f, Color.LTGRAY))
        contentFrame.addView(compassPanel)

        mapView = MapView(this).apply {
            setTileSource(TileSourceFactory.MAPNIK)
            setMultiTouchControls(true)
            controller.setZoom(4.5)
            controller.setCenter(GeoPoint(targetLat, targetLon))
        }
        qiblaLine = Polyline(mapView).apply {
            setGeodesic(true)
            outlinePaint.color = Color.rgb(225, 55, 48)
            outlinePaint.strokeWidth = 7f
            title = "خط مستقیم موقعیت شما تا کعبه"
        }
        locationMarker = Marker(mapView).apply {
            title = "موقعیت فعلی شما"
            snippet = "مکان دریافت‌شده از GPS گوشی"
            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM)
        }
        targetMarker = Marker(mapView).apply {
            position = GeoPoint(targetLat, targetLon)
            title = "کعبه مکرمه"
            snippet = "21.422487, 39.826206"
            icon = BitmapDrawable(resources, makeKaabaIcon())
            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM)
        }
        mapView.overlays.add(CopyrightOverlay(this))
        mapView.overlays.add(qiblaLine)
        mapView.overlays.add(locationMarker)
        mapView.overlays.add(targetMarker)
        mapInfoView = label("در انتظار دریافت موقعیت GPS…", 12f, Color.WHITE).apply {
            setPadding(14, 10, 14, 10)
            setBackgroundColor(Color.argb(220, 12, 20, 27))
        }

        compassButton.setOnClickListener { showMode("compass") }
        mapButton.setOnClickListener { showMode("map") }
        setContentView(root)

        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED ||
            checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
            startGps()
        } else {
            requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), 7)
        }
        showMode("compass")
    }

    private fun modeButton(text: String) = Button(this).apply {
        this.text = text
        textSize = 14f
        isAllCaps = false
        setTextColor(Color.WHITE)
        setBackgroundColor(Color.rgb(35,48,58))
    }

    private fun showMode(mode: String) {
        currentMode = mode
        compassPanel.visibility = if (mode == "compass") View.VISIBLE else View.GONE
        mapView.visibility = if (mode == "map") View.VISIBLE else View.GONE
        if (::mapInfoView.isInitialized) mapInfoView.visibility = if (mode == "map") View.VISIBLE else View.GONE
        if (mode == "map") {
            if (mapView.parent == null) {
                contentFrame.addView(mapView, FrameLayout.LayoutParams(-1, -1))
                contentFrame.addView(mapInfoView, FrameLayout.LayoutParams(-1, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP))
            }
            mapView.onResume()
            if (located && !mapInitialized) fitMapToBothPoints()
            mapView.invalidate()
        } else {
            dial.invalidate()
        }
    }

    override fun onResume() {
        super.onResume()
        val s = sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
        if (s != null) sensors.registerListener(this, s, SensorManager.SENSOR_DELAY_GAME)
        else sensors.getDefaultSensor(Sensor.TYPE_ORIENTATION)?.let {
            sensors.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME)
        }
        if (::mapView.isInitialized && currentMode == "map") mapView.onResume()
    }

    override fun onPause() {
        if (::mapView.isInitialized) mapView.onPause()
        sensors.unregisterListener(this)
        super.onPause()
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onSensorChanged(e: SensorEvent) {
        if (e.sensor.type == Sensor.TYPE_ROTATION_VECTOR) {
            // Rotation Vector combines the phone's magnetic field sensor with motion sensors.
            val matrix = FloatArray(9)
            val orientation = FloatArray(3)
            SensorManager.getRotationMatrixFromVector(matrix, e.values)
            SensorManager.getOrientation(matrix, orientation)
            azimuth = ((Math.toDegrees(orientation[0].toDouble()) + 360) % 360).toFloat()
        } else if (e.sensor.type == Sensor.TYPE_ORIENTATION) {
            azimuth = (e.values[0] + 360) % 360
        }
        if (::dial.isInitialized) dial.invalidate()
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        if (code == 7 && results.isNotEmpty() && results.any { it == PackageManager.PERMISSION_GRANTED }) {
            startGps()
        } else if (::gpsView.isInitialized) {
            gpsView.text = "برای نمایش موقعیت و خط روی نقشه، مجوز مکان لازم است."
        }
    }

    @Suppress("MissingPermission")
    private fun startGps() {
        try {
            val hasFine = checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
            val provider = when {
                hasFine && locations.isProviderEnabled(LocationManager.GPS_PROVIDER) -> LocationManager.GPS_PROVIDER
                locations.isProviderEnabled(LocationManager.NETWORK_PROVIDER) -> LocationManager.NETWORK_PROVIDER
                else -> {
                    gpsView.text = "مکان‌یابی گوشی خاموش است؛ GPS را روشن کنید."
                    return
                }
            }
            val listener = object : LocationListener {
                override fun onLocationChanged(l: Location) {
                    currentLat = l.latitude
                    currentLon = l.longitude
                    located = true
                    bearing = bearingTo(currentLat, currentLon, targetLat, targetLon)
                    val out = FloatArray(1)
                    Location.distanceBetween(currentLat, currentLon, targetLat, targetLon, out)
                    bearingView.text = "جهت قبله نسبت به شمال: ${bearing.roundToInt()}°"
                    mapInfoView.text = "جهت قبله: ${bearing.roundToInt()}°   |   فاصله: ${"%.1f".format(out[0] / 1000)} کیلومتر\nموقعیت شما: ${"%.5f".format(currentLat)}, ${"%.5f".format(currentLon)}   |   دقت GPS: ${l.accuracy.roundToInt()} متر"
                    distanceView.text = "فاصله تا مقصد: ${"%.2f".format(out[0] / 1000)} کیلومتر"
                    gpsView.text = "GPS: ${"%.5f".format(currentLat)}, ${"%.5f".format(currentLon)} | دقت ${l.accuracy.roundToInt()} متر"
                    updateMapLocation()
                    dial.invalidate()
                }
                override fun onProviderEnabled(provider: String) {}
                override fun onProviderDisabled(provider: String) {
                    gpsView.text = "مکان‌یابی خاموش است."
                }
            }
            locations.requestLocationUpdates(provider, 1500L, 1f, listener, Looper.getMainLooper())
            locations.getLastKnownLocation(provider)?.let { listener.onLocationChanged(it) }
        } catch (_: Exception) {
            gpsView.text = "GPS در دسترس نیست؛ مکان را روشن کنید."
        }
    }

    private fun updateMapLocation() {
        if (!::mapView.isInitialized) return
        val here = GeoPoint(currentLat, currentLon)
        locationMarker.position = here
        qiblaLine.setPoints(listOf(here, GeoPoint(targetLat, targetLon)))
        if (currentMode == "map" && !mapInitialized) fitMapToBothPoints()
        mapView.invalidate()
    }

    private fun fitMapToBothPoints() {
        if (!located) return
        val north = max(currentLat, targetLat)
        val south = min(currentLat, targetLat)
        val east = max(currentLon, targetLon)
        val west = min(currentLon, targetLon)
        val box = BoundingBox(north, east, south, west).increaseByScale(1.25f)
        mapView.post {
            mapView.zoomToBoundingBox(box, true, 48)
            mapInitialized = true
        }
    }

    private fun makeKaabaIcon(): Bitmap {
        val bitmap = Bitmap.createBitmap(96, 112, Bitmap.Config.ARGB_8888)
        val c = Canvas(bitmap)
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        val top = Path().apply {
            moveTo(48f, 8f); lineTo(84f, 27f); lineTo(48f, 47f); lineTo(12f, 27f); close()
        }
        val side = Path().apply {
            moveTo(12f, 27f); lineTo(48f, 47f); lineTo(48f, 96f); lineTo(12f, 76f); close()
        }
        val front = Path().apply {
            moveTo(48f, 47f); lineTo(84f, 27f); lineTo(84f, 76f); lineTo(48f, 96f); close()
        }
        p.color = Color.rgb(18,18,20); c.drawPath(side,p); c.drawPath(front,p)
        p.color = Color.rgb(35,35,38); c.drawPath(top,p)
        p.color = Color.rgb(214,174,77); p.style = Paint.Style.STROKE; p.strokeWidth = 5f
        c.drawLine(15f,39f,48f,58f,p); c.drawLine(48f,58f,81f,39f,p)
        p.style = Paint.Style.FILL
        c.drawCircle(48f,103f,5f,p)
        return bitmap
    }

    private fun bearingTo(a: Double, b: Double, c: Double, d: Double): Float {
        val p1 = Math.toRadians(a)
        val p2 = Math.toRadians(c)
        val dl = Math.toRadians(d - b)
        val y = sin(dl) * cos(p2)
        val x = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl)
        return ((Math.toDegrees(atan2(y, x)) + 360) % 360).toFloat()
    }

    inner class CompassView(context: Context) : View(context) {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        override fun onDraw(c: Canvas) {
            super.onDraw(c)
            val x = width / 2f
            val y = height / 2f
            val r = min(width, height) * .42f
            p.color = Color.rgb(18,27,35); p.style = Paint.Style.FILL; c.drawCircle(x,y,r+12,p)
            p.color = Color.rgb(190,157,83); p.style = Paint.Style.STROKE; p.strokeWidth = 3f; c.drawCircle(x,y,r,p)
            c.save(); c.rotate(-azimuth,x,y)
            for (i in 0 until 72) {
                val a = Math.toRadians(i * 5.0 - 90)
                val major = i % 6 == 0
                p.color = if (major) Color.rgb(230,204,145) else Color.GRAY
                p.strokeWidth = if (major) 2.5f else 1f
                val inner = r - if (major) 22f else 11f
                c.drawLine(x+cos(a).toFloat()*inner,y+sin(a).toFloat()*inner,
                    x+cos(a).toFloat()*(r-3),y+sin(a).toFloat()*(r-3),p)
            }
            val labels = arrayOf("شمال","شرق","جنوب","غرب")
            for (i in 0..3) {
                val a = Math.toRadians(i * 90.0 - 90)
                p.style = Paint.Style.FILL; p.textSize = 18f; p.typeface = Typeface.DEFAULT_BOLD; p.textAlign = Paint.Align.CENTER
                p.color = if (i == 0) Color.RED else Color.WHITE
                c.drawText(labels[i],x+cos(a).toFloat()*(r-42),y+sin(a).toFloat()*(r-42)+7,p)
            }
            c.restore()
            c.save(); c.rotate(bearing-azimuth,x,y)
            val arrow = Path().apply { moveTo(x,y-r*.70f); lineTo(x-13,y+8); lineTo(x+13,y+8); close() }
            p.color = Color.rgb(235,48,45); p.style = Paint.Style.FILL; c.drawPath(arrow,p)
            c.restore()
            p.color = Color.rgb(240,190,70); c.drawCircle(x,y,9f,p)
            p.color = Color.WHITE; p.textSize = 14f; p.textAlign = Paint.Align.CENTER
            c.drawText("عقربه قرمز = جهت قبله",x,y+r+34,p)
        }
    }
}
