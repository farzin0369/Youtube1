package ir.azarm.compass

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.*
import android.hardware.*
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import android.os.Looper
import android.view.View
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
    private var azimuth = 0f
    private var bearing = 0f
    private var currentLat = 0.0
    private var currentLon = 0.0
    private var located = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        sensors = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        locations = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        window.statusBarColor = Color.rgb(8,13,18)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(18, 24, 18, 18)
            setBackgroundColor(Color.rgb(8,13,18))
        }
        fun label(value: String, size: Float, color: Int = Color.WHITE) =
            TextView(this).apply { text=value; textSize=size; setTextColor(color); gravity=Gravity.CENTER }
        root.addView(label("قبله‌نمای ایران", 27f, Color.rgb(224,190,104)))
        root.addView(label("قطب‌نمای مقصد ثابت", 14f, Color.LTGRAY))
        dial = CompassView(this)
        root.addView(dial, LinearLayout.LayoutParams(-1, 0, 1f))
        bearingView = label("جهت مقصد: در انتظار GPS", 18f)
        distanceView = label("فاصله تا مقصد: —", 17f, Color.rgb(224,190,104))
        gpsView = label("موقعیت فعلی: در حال دریافت…", 13f, Color.LTGRAY)
        root.addView(bearingView); root.addView(distanceView); root.addView(gpsView)
        root.addView(label("مقصد: 28.018381° N, 56.221052° E", 12f, Color.LTGRAY))
        setContentView(root)
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) startGps()
        else requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), 7)
    }

    override fun onResume() {
        super.onResume()
        val s = sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
        if (s != null) sensors.registerListener(this, s, SensorManager.SENSOR_DELAY_GAME)
        else sensors.getDefaultSensor(Sensor.TYPE_ORIENTATION)?.let { sensors.registerListener(this,it,SensorManager.SENSOR_DELAY_GAME) }
    }
    override fun onPause() { super.onPause(); sensors.unregisterListener(this) }
    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
    override fun onSensorChanged(e: SensorEvent) {
        if (e.sensor.type == Sensor.TYPE_ROTATION_VECTOR) {
            val matrix = FloatArray(9); val o = FloatArray(3)
            SensorManager.getRotationMatrixFromVector(matrix,e.values)
            SensorManager.getOrientation(matrix,o)
            azimuth = ((Math.toDegrees(o[0].toDouble())+360)%360).toFloat()
        } else if (e.sensor.type == Sensor.TYPE_ORIENTATION) azimuth = (e.values[0]+360)%360
        dial.invalidate()
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code,permissions,results)
        if (code == 7 && results.isNotEmpty() && results[0] == PackageManager.PERMISSION_GRANTED) startGps()
        else gpsView.text = "برای نمایش جهت، مجوز مکان لازم است."
    }
    @Suppress("MissingPermission")
    private fun startGps() {
        try {
            val provider = if (locations.isProviderEnabled(LocationManager.GPS_PROVIDER)) LocationManager.GPS_PROVIDER else LocationManager.NETWORK_PROVIDER
            val listener = object : LocationListener {
                override fun onLocationChanged(l: Location) {
                    currentLat=l.latitude; currentLon=l.longitude; located=true
                    bearing = bearingTo(currentLat,currentLon,targetLat,targetLon)
                    val out=FloatArray(1); Location.distanceBetween(currentLat,currentLon,targetLat,targetLon,out)
                    bearingView.text = "جهت مقصد: ${bearing.roundToInt()}°"
                    distanceView.text = "فاصله تا مقصد: ${"%.2f".format(out[0]/1000)} کیلومتر"
                    gpsView.text = "موقعیت: ${"%.5f".format(currentLat)}, ${"%.5f".format(currentLon)} | دقت ${l.accuracy.roundToInt()} متر"
                    dial.invalidate()
                }
                override fun onProviderEnabled(provider: String) {}
                override fun onProviderDisabled(provider: String) { gpsView.text="موقعیت‌یابی خاموش است." }
            }
            locations.requestLocationUpdates(provider,1500L,1f,listener,Looper.getMainLooper())
            locations.getLastKnownLocation(provider)?.let { listener.onLocationChanged(it) }
        } catch (_: Exception) { gpsView.text="GPS در دسترس نیست؛ مکان را روشن کنید." }
    }
    private fun bearingTo(a:Double,b:Double,c:Double,d:Double):Float {
        val p1=Math.toRadians(a); val p2=Math.toRadians(c); val dl=Math.toRadians(d-b)
        val y=sin(dl)*cos(p2); val x=cos(p1)*sin(p2)-sin(p1)*cos(p2)*cos(dl)
        return ((Math.toDegrees(atan2(y,x))+360)%360).toFloat()
    }

    inner class CompassView(context: Context) : View(context) {
        private val p=Paint(Paint.ANTI_ALIAS_FLAG)
        override fun onDraw(c: Canvas) {
            super.onDraw(c)
            val x=width/2f; val y=height/2f; val r=min(width,height)*.42f
            p.color=Color.rgb(18,27,35); p.style=Paint.Style.FILL; c.drawCircle(x,y,r+12,p)
            p.color=Color.rgb(190,157,83); p.style=Paint.Style.STROKE; p.strokeWidth=3f; c.drawCircle(x,y,r,p)
            c.save(); c.rotate(-azimuth,x,y)
            for(i in 0 until 72) {
                val a=Math.toRadians(i*5.0-90); val major=i%6==0
                p.color=if(major) Color.rgb(230,204,145) else Color.GRAY
                p.strokeWidth=if(major) 2.5f else 1f
                val inner=r-if(major) 22f else 11f
                c.drawLine(x+cos(a).toFloat()*inner,y+sin(a).toFloat()*inner,x+cos(a).toFloat()*(r-3),y+sin(a).toFloat()*(r-3),p)
            }
            val labels=arrayOf("شمال","شرق","جنوب","غرب")
            for(i in 0..3) {
                val a=Math.toRadians(i*90.0-90)
                p.style=Paint.Style.FILL; p.textSize=18f; p.typeface=Typeface.DEFAULT_BOLD; p.textAlign=Paint.Align.CENTER
                p.color=if(i==0) Color.RED else Color.WHITE
                c.drawText(labels[i],x+cos(a).toFloat()*(r-42),y+sin(a).toFloat()*(r-42)+7,p)
            }
            c.restore()
            c.save(); c.rotate(bearing-azimuth,x,y)
            val arrow=Path().apply { moveTo(x,y-r*.70f); lineTo(x-13,y+8); lineTo(x+13,y+8); close() }
            p.color=Color.rgb(235,48,45); p.style=Paint.Style.FILL; c.drawPath(arrow,p)
            c.restore()
            p.color=Color.rgb(240,190,70); c.drawCircle(x,y,9f,p)
            p.color=Color.WHITE; p.textSize=14f; p.textAlign=Paint.Align.CENTER
            c.drawText("عقربه قرمز = مقصد",x,y+r+34,p)
        }
    }
}