<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.28.0">
  <renderer-v2 type="singleSymbol">
    <symbols>
      <symbol type="marker" name="0">
        <layer class="SimpleMarker">
          <prop k="color" v="0,0,255,255"/>
          <prop k="size" v="3"/>
          <prop k="outline_color" v="255,255,255,255"/>
          <prop k="outline_width" v="0.5"/>
        </layer>
      </symbol>
    </symbols>
  </renderer-v2>
  <labeling type="simple">
    <settings>
      <text-style fontFamily="Arial" fontSize="10" textColor="0,0,255,255">
        <text-format>
          <![CDATA[concat('ID:', "id", '\n', round("diameter_m",1), 'm')]]>
        </text-format>
      </text-style>
    </settings>
  </labeling>
</qgis>
