# state file generated using paraview version 5.10.0-RC1

# uncomment the following three lines to ensure this script works in future versions
#import paraview
#paraview.compatibility.major = 5
#paraview.compatibility.minor = 10

import os
import json

#### import the simple module from the paraview
from paraview.simple import *

paraview.simple._DisableFirstRenderCameraReset()


# ----------------------------------------------------------------
# load config.ylm
# ----------------------------------------------------------------

script_dir=os.path.dirname(os.path.realpath(__file__))

## ask user to select config file

def ask(script_dir):
    config_files = sorted(
        name for name in os.listdir(script_dir)
        if name.startswith("config") and name.endswith(".json")
    )

    if not config_files:
        raise FileNotFoundError("No config*.json file found in script folder.")

    if "config.json" in config_files:
        default_name = "config.json"
    else:
        default_name = config_files[0]

    options = {str(i + 1): name for i, name in enumerate(config_files)}

    print("Select config file:")
    for key, name in options.items():
        suffix = " (default)" if name == default_name else ""
        print(f"{key}) {name}{suffix}")
    print(f"Press Enter for default: {default_name}")

    prompt_lines = [
        f"Choice [1-{len(config_files)}]",
        "",
        "Available",
    ]
    prompt_lines.extend(
        f"{key}) {name}{' (default)' if name == default_name else ''}"
        for key, name in options.items()
    )
    prompt_lines.append("\nEnter selection number")
    #prompt_lines.append(f"Press Enter for default: {default_name}")

    try:
        choice = input("\n".join(prompt_lines)).strip()
    except (EOFError, KeyboardInterrupt):
        return None

    if choice.lower() in {"exit", "quit", "q"}:
        return None

    if not choice:
        selected_name = default_name
    elif choice in options:
        selected_name = options[choice]
    elif choice in config_files:
        selected_name = choice
    else:
        print(f"Invalid selection ({choice}). Falling back to {default_name}.")
        selected_name = default_name

    return os.path.join(script_dir, selected_name)

config_path = ask(script_dir)

if config_path is None:
    print("Selection canceled. Exiting without changes.")
    raise RuntimeError("Selection canceled by user.")

with open(config_path, "r") as f:
    config = json.load(f)


# ----------------------------------------------------------------
# setup variables from config
# ----------------------------------------------------------------

work_folder=config["work_folder"]
project_name=config["project_name"]
project_folder=os.path.join(work_folder, project_name)
print(project_folder)

var_name=config["varname"]
unit=config["units"]
sample_csv = config["samples"]

geom_name=config["geometry"]["name"]
geom_ext=config["geometry"]["ext"]
sub = config["geometry"].get("sub", "")

vario=config["vario"]["dir"] + config["vario"]["dim"]
comp_geom = config["compute"].get("geom", "")
if not comp_geom:
    comp_geom = geom_name
print(comp_geom)


## check if sub is empty
if not sub:
    compute_sim=f"{var_name}_{vario}_{comp_geom}"
else:
    compute_sim=f"{var_name}_{sub}_{vario}_{comp_geom}"


geom_folder=os.path.join(project_folder, "out", "geometry", "surf")
compute_folder=os.path.join(project_folder, "out", "compute")
print(geom_folder)
print(compute_folder)

space = os.path.join(
    config["compute"].get("space", ""),
    config["compute"].get("where", "")
).strip(os.sep)
print(space)

sim_name=var_name + '_'+ config["compute"]["var"]

csv_file = os.path.join(script_dir, "..", "..", compute_folder, compute_sim, space, f"{sim_name}.csv")
obj_file = os.path.join(script_dir, "..", "..", geom_folder, f"{geom_name}.{geom_ext}")
samplescsv_file = os.path.join(script_dir, "..", "data", sample_csv)

print("CSV: ", csv_file)
print("MESH: ", obj_file)
print("Samples CSV: ", samplescsv_file)


# ----------------------------------------------------------------
# Pre processing samples csv file - remove headers 
# ----------------------------------------------------------------
with open(samplescsv_file, 'r') as f:
    lines = f.readlines()

header = lines[0]
data = [header] + lines[6:]
samplescsv_file_clean = os.path.join(script_dir, "..", "data", "samples.csv")
with open(samplescsv_file_clean, 'w') as f:
    f.writelines(data)


# ----------------------------------------------------------------
# CSV Readers - sample points
# ----------------------------------------------------------------
# create a new 'CSV Reader'
samplescsv = CSVReader(registrationName=sample_csv, FileName=[samplescsv_file_clean])
samplescsv.UseStringDelimiter = 0
samplescsv.HaveHeaders = 1
samplescsv.FieldDelimiterCharacters = ';'

# create a new 'Table To Points'
tableToPoints1 = TableToPoints(registrationName='TableToPoints1', Input=samplescsv)
tableToPoints1.XColumn = config["columns"]["samples"]["x"]
tableToPoints1.YColumn = config["columns"]["samples"]["y"]
tableToPoints1.ZColumn = config["columns"]["samples"]["z"]
tableToPoints1.KeepAllDataArrays = 1


# ----------------------------------------------------------------
# CSV Readers - simulation results
# ----------------------------------------------------------------

# create a new 'CSV Reader'
p_ccsv = CSVReader(registrationName=var_name, FileName=[csv_file])
p_ccsv.UseStringDelimiter = 0
p_ccsv.HaveHeaders = 0
p_ccsv.FieldDelimiterCharacters = ''
p_ccsv.AddTabFieldDelimiter = 1

# create a new 'Table To Points'
tableToPoints2 = TableToPoints(registrationName='TableToPoints2', Input=p_ccsv)
tableToPoints2.XColumn = config["columns"]["scalarfield"]["x"]
tableToPoints2.YColumn = config["columns"]["scalarfield"]["y"]
tableToPoints2.ZColumn = config["columns"]["scalarfield"]["z"]
tableToPoints2.KeepAllDataArrays = 1

# create a new 'Triangulate'
triangulate1 = Triangulate(registrationName='Triangulate1', Input=tableToPoints2)

# create a new 'Point Data to Cell Data'
pointDatatoCellData1 = PointDatatoCellData(registrationName='PointDatatoCellData1', Input=triangulate1)
pointDatatoCellData1.PointDataArraytoprocess = config["columns"]["scalarfield"]["value"]
pointDatatoCellData1.PassPointData = 1

# ----------------------------------------------------------------
# OBJ Reader
# ----------------------------------------------------------------

# create a new 'Wavefront OBJ Reader'
areaobj = WavefrontOBJReader(registrationName=geom_name, FileName=obj_file)

# create a new 'Append Attributes'
appendAttributes1 = AppendAttributes(registrationName='AppendAttributes1', Input=[areaobj, pointDatatoCellData1])


# ----------------------------------------------------------------
# setup the visualization in view 'renderView1'
# ----------------------------------------------------------------

# ----------------------------------------------------------------
# restore active source
SetActiveSource(appendAttributes1)
# ----------------------------------------------------------------

# get active source.
appendAttributes1 = GetActiveSource()

# get active view
renderView1 = GetActiveViewOrCreate('RenderView')

# show data from appendAttributes1
appendAttributes1Display = Show(appendAttributes1, renderView1, 'GeometryRepresentation')

# Categorical palette of the reference section (classes 1-8, RGB in [0, 1]), as in the original example;
# class codes of the paper: 5 = St (light blue), 6 = CC (blue)
CLASS_COLORS = [1.0, 1.0, 1.0, 0.9607843137254902, 0.9647058823529412, 0.34901960784313724, 0.796078431372549, 0.6745098039215687, 0.2784313725490196, 0.5490196078431373, 0.4117647058823529, 0.2823529411764706, 0.2549019607843137, 0.6705882352941176, 0.9490196078431372, 0.2627450980392157, 0.26666666666666666, 0.9294117647058824, 0.26666666666666666, 0.6745098039215687, 0.3058823529411765, 0.26666666666666666, 0.26666666666666666, 0.26666666666666666]

def set_class_colors(lut, n_cat):
    """Apply CLASS_COLORS to a categorical lookup table (only when it has the 8 classes of the palette)."""
    if 3 * n_cat == len(CLASS_COLORS):
        lut.IndexedColors = CLASS_COLORS
        lut.IndexedOpacities = [1.0] * n_cat

# get color transfer function/color map for 'Field0'
field0LUT = GetColorTransferFunction(config["columns"]["scalarfield"]["value"])
if config["columns"]["scalarfield"]["cat"]:
    field0LUT.InterpretValuesAsCategories=1
    field0LUT.AnnotationsInitialized=1
    field0LUT.ScalarRangeInitialized=1.0
        
    num_classes = int(config["columns"]["scalarfield"]["n_cat"])
    field0LUT.NumberOfTableValues = num_classes
    
    values = [str(i) for i in range(1, num_classes + 1)]
    field0LUT.Annotations = [item for v in values for item in (v, v)]
    field0LUT.ActiveAnnotatedValues = values
    set_class_colors(field0LUT, num_classes)

appendAttributes1Display.Representation = 'Surface'
appendAttributes1Display.ColorArrayName = ['CELLS', config["columns"]["scalarfield"]["value"]]
appendAttributes1Display.LookupTable = field0LUT

# get color legend/bar for field0LUT in view renderView1
field0LUTColorBar = GetScalarBar(field0LUT, renderView1)
field0LUTColorBar.Title = var_name + '_' + config["compute"]["var"]
field0LUTColorBar.ComponentTitle = '['+ config["compute"]["units"]+']'
field0LUTColorBar.HorizontalTitle = 1
field0LUTColorBar.RangeLabelFormat = '%-#7.3g'


# show data from tableToPoints1
tableToPoints1Display = Show(tableToPoints1, renderView1, 'GeometryRepresentation')

# get separate color transfer function/color map for points
# set separate color map
tableToPoints1Display.UseSeparateColorMap = True
p_cLUT = GetColorTransferFunction( config["columns"]["samples"]["value"], tableToPoints1Display, separate=True)
if config["columns"]["samples"]["cat"]:
    p_cLUT.InterpretValuesAsCategories=1
    p_cLUT.AnnotationsInitialized=1
    p_cLUT.ScalarRangeInitialized=1.0
        
    num_classes = int(config["columns"]["samples"]["n_cat"])
    p_cLUT.NumberOfTableValues = num_classes
    
    values = [str(i) for i in range(1, num_classes + 1)]
    p_cLUT.Annotations = [item for v in values for item in (v, v)]
    p_cLUT.ActiveAnnotatedValues = values
    set_class_colors(p_cLUT, num_classes)

# trace defaults for the display properties.
tableToPoints1Display.Representation = 'Points'
tableToPoints1Display.ColorArrayName = ['POINTS', config["columns"]["samples"]["value"]]
tableToPoints1Display.LookupTable = p_cLUT
tableToPoints1Display.PointSize = 5.0

# show color legend
##tableToPoints1Display.SetScalarBarVisibility(renderView1, True)

# rescale the color map for points
if not config["columns"]["samples"]["cat"]:
    p_cLUT.RescaleTransferFunctionToDataRange()

# get color legend/bar for p_cLUT in view renderView1
p_cLUTColorBar = GetScalarBar(p_cLUT, renderView1)
p_cLUTColorBar.Title = var_name
p_cLUTColorBar.ComponentTitle = '['+ unit +']'
p_cLUTColorBar.HorizontalTitle = 1
p_cLUTColorBar.RangeLabelFormat = '%-#7.3g'
p_cLUTColorBar.WindowLocation='Upper Right Corner'

appendAttributes1Display.SetScalarBarVisibility(renderView1, True)
tableToPoints1Display.SetScalarBarVisibility(renderView1, True)



# set scalar coloring
ColorBy(appendAttributes1Display, ('CELLS', config["columns"]["scalarfield"]["value"]))

# reset view to fit data bounds
renderView1.ResetCamera()
#renderView1.CameraPosition = [23.673108484339377, 26.10432893807473, 136.60254037844388]
#renderView1.CameraFocalPoint = [23.673108484339377, 26.10432893807473, 0.0]
#renderView1.CameraFocalDisk = 1.0

# To save a specific target resolution, rather than using the
# the current view (or layout) size, and override the color palette.
if config["output"]["save"]:
    directory = os.path.join(script_dir, '..', '..', project_folder, config["output"]["dir"])
    if not os.path.exists(directory): 
	    os.mkdir(directory)

    SaveScreenshot(os.path.join(directory, sim_name + '.' + config["output"]["format"]), renderView1, ImageResolution=[3000, 3000], FontScaling=True, OverrideColorPalette='WhiteBackground', TransparentBackground=False)
    #SaveScreenshot(os.path.join(directory, sim_name + '.png'), renderView1, FontScaling=True, OverrideColorPalette='WhiteBackground', TransparentBackground=False)


if __name__ == '__main__':
    # generate extracts
    SaveExtracts(ExtractsOutputDirectory='extracts')
