import React from "react";
import { Composition } from "remotion";
import "./fonts";
import { timeline } from "./data";
import { PartnerVideo } from "./PartnerVideo";

export const Root: React.FC = () => (
  <>
    <Composition
      id="partner-vertical"
      component={PartnerVideo}
      width={1080}
      height={1920}
      fps={timeline.fps}
      durationInFrames={timeline.durationFrames}
    />
    <Composition
      id="partner-horizontal"
      component={PartnerVideo}
      width={1920}
      height={1080}
      fps={timeline.fps}
      durationInFrames={timeline.durationFrames}
    />
  </>
);
